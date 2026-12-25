"""Text-to-speech provider abstraction with fallback support.

Supports Gnani Timbre V2.5 as the primary provider.  The interface is
designed so additional TTS providers can be added later.
"""

from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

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


class TimbreTTSProvider(TTSProvider):
    """Gnani Timbre V2.5 text-to-speech provider."""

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


def _build_timbre_provider() -> Optional[TTSProvider]:
    api_key = os.getenv("TIMBRE_API_KEY")
    if not api_key:
        return None
    return TimbreTTSProvider(api_key=api_key)


def create_tts_provider() -> Optional[TTSProvider]:
    """Build the configured TTS provider."""
    return _build_timbre_provider()


def synthesize_speech(text: str, language: str = "hi-IN") -> bytes:
    """Convert text into MP3 audio using the configured TTS provider."""
    provider = create_tts_provider()
    if provider is None:
        raise RuntimeError("TTS provider is not configured.")

    return provider.synthesize(text=text, language=language)
