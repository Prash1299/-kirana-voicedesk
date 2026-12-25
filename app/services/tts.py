"""Text-to-speech provider abstraction with fallback support.

Evon is the primary TTS provider.  Gnani Timbre is available as a fallback.
"""

from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

import requests
from dotenv import load_dotenv
from gnani.tts import GnaniTTSClient, AudioConfig

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=False)

logger = logging.getLogger("kirana_voicedesk.tts")


class TTSProvider(ABC):
    """Interface for text-to-speech providers."""

    @abstractmethod
    def synthesize(
        self,
        text: str,
        language: str = "hi-IN",
    ) -> bytes:
        """Convert text to speech and return MP3 audio bytes."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable provider name."""


class EvonTTSProvider(TTSProvider):
    """Evon text-to-speech provider (primary)."""

    def __init__(self, api_key: str, base_url: str):
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    @property
    def name(self) -> str:
        return "evon"

    def synthesize(
        self,
        text: str,
        language: str = "hi-IN",
    ) -> bytes:
        if not text or not text.strip():
            raise ValueError("Text cannot be empty.")

        headers = {
            "X-API-Key-ID": self._api_key,
            "Content-Type": "application/json",
        }

        body = {
            "text": text.strip(),
            "language": language,
            "voice": "Nalini",
            "model": "timbre-v2.5",
            "speed": 1.0,
            "audio_config": {
                "container": "mp3",
                "sample_rate": 48000,
                "bitrate": "128k",
            },
        }

        try:
            response = requests.post(
                f"{self._base_url}/inference",
                headers=headers,
                json=body,
                timeout=30,
            )
            response.raise_for_status()

            audio = response.content
            if not audio:
                raise RuntimeError("Evon returned empty audio.")

            return audio

        except requests.RequestException as exc:
            logger.error("Evon TTS connection error: %s", str(exc))
            raise RuntimeError("Could not connect to Evon TTS.") from exc


class TimbreTTSProvider(TTSProvider):
    """Gnani Timbre V2.5 text-to-speech provider (fallback)."""

    def __init__(self, api_key: str):
        self._api_key = api_key

    @property
    def name(self) -> str:
        return "timbre"

    def synthesize(
        self,
        text: str,
        language: str = "hi-IN",
    ) -> bytes:
        if not text or not text.strip():
            raise ValueError("Text cannot be empty.")

        client = GnaniTTSClient(api_key=self._api_key)

        audio = client.synthesize(
            text=text.strip(),
            model="timbre-v2.5",
            language=language,
            voice="Nalini",
            speed=1.0,
            audio_config=AudioConfig(
                container="mp3",
                sample_rate=48000,
                bitrate="128k",
            ),
        )

        if not audio:
            raise RuntimeError("Timbre returned empty audio.")

        return audio


def _build_evon_tts_provider() -> Optional[TTSProvider]:
    api_key = os.getenv("EVON_API_KEY")
    base_url = os.getenv("EVON_TTS_BASE_URL", "").strip()
    if not api_key or not base_url:
        return None
    return EvonTTSProvider(api_key=api_key, base_url=base_url)


def _build_timbre_provider() -> Optional[TTSProvider]:
    api_key = os.getenv("TIMBRE_API_KEY")
    if not api_key:
        return None
    return TimbreTTSProvider(api_key=api_key)


def create_tts_provider() -> Optional[TTSProvider]:
    """Build the configured TTS provider.

    Evon is primary when ``EVON_API_KEY`` and ``EVON_TTS_BASE_URL`` are set.
    Falls back to Timbre if Evon is not configured.
    """
    # Try Evon first (primary)
    provider = _build_evon_tts_provider()
    if provider is not None:
        return provider

    # Fall back to Timbre
    provider = _build_timbre_provider()
    if provider is not None:
        logger.info("Evon TTS not configured, using Timbre as fallback.")
        return provider

    return None


def synthesize_speech(text: str, language: str = "hi-IN") -> bytes:
    """Convert text into MP3 audio using the configured TTS provider.

    Tries Evon first (primary), then falls back to Timbre if Evon is
    unreachable or returns an error.
    """
    providers: list[TTSProvider] = []

    evon = _build_evon_tts_provider()
    if evon is not None:
        providers.append(evon)

    timbre = _build_timbre_provider()
    if timbre is not None:
        providers.append(timbre)

    if not providers:
        raise RuntimeError("TTS provider is not configured.")

    last_error: Optional[Exception] = None
    for provider in providers:
        try:
            return provider.synthesize(text=text, language=language)
        except Exception as exc:  # noqa: BLE001 - fall through to next provider
            last_error = exc
            logger.warning(
                "TTS provider %s failed: %s", provider.name, exc
            )
            continue

    raise RuntimeError(
        f"All TTS providers failed. Last error: {last_error}"
    )
