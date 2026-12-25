"""Speech-to-text provider abstraction with fallback support.

Evon is the primary STT provider.  Gnani Prisma is available as a fallback.
"""

from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

import requests
from dotenv import load_dotenv
from fastapi import HTTPException, UploadFile
import subprocess
import imageio_ffmpeg

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=False)

logger = logging.getLogger("kirana_voicedesk.stt")


class STTProvider(ABC):
    """Interface for speech-to-text providers."""

    @abstractmethod
    def transcribe(
        self,
        audio_bytes: bytes,
        filename: str,
        content_type: str,
        language_code: str = "hi-IN",
    ) -> str:
        """Transcribe audio bytes and return the text transcript."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable provider name."""


class EvonSTTProvider(STTProvider):
    """Evon speech-to-text provider (primary)."""

    def __init__(self, api_key: str, base_url: str):
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    @property
    def name(self) -> str:
        return "evon"

    def transcribe(
        self,
        audio_bytes: bytes,
        filename: str,
        content_type: str,
        language_code: str = "hi-IN",
    ) -> str:
        try:
            response = requests.post(
                f"{self._base_url}/transcribe",
                headers={"Authorization": f"Bearer {self._api_key}"},
                files={
                    "audio_file": (
                        filename,
                        audio_bytes,
                        content_type,
                    )
                },
                data={
                    "language_code": language_code,
                    "format": "transcribe",
                },
                timeout=60,
            )

            if not response.ok:
                logger.warning("Evon STT HTTP status: %s", response.status_code)
                logger.warning("Evon STT response: %s", response.text[:1000])
                raise HTTPException(
                    status_code=502,
                    detail=f"Evon STT transcription failed (HTTP {response.status_code}).",
                )

            result = response.json()
            transcript = result.get("transcript", "").strip()

            if not transcript:
                raise HTTPException(
                    status_code=502,
                    detail="Evon STT returned an empty transcript.",
                )

            return transcript

        except requests.RequestException as exc:
            logger.error("Evon STT connection error: %s", str(exc))
            raise HTTPException(
                status_code=502,
                detail="Could not connect to Evon STT.",
            ) from exc


class PrismaSTTProvider(STTProvider):
    """Gnani Prisma V2.5 speech-to-text provider (fallback)."""

    def __init__(self, api_key: str, base_url: str):
        self._api_key = api_key
        self._base_url = base_url

    @property
    def name(self) -> str:
        return "prisma"

    def transcribe(
        self,
        audio_bytes: bytes,
        filename: str,
        content_type: str,
        language_code: str = "hi-IN",
    ) -> str:
        try:
            response = requests.post(
                self._base_url,
                headers={"X-API-Key-ID": self._api_key},
                files={
                    "audio_file": (
                        filename,
                        audio_bytes,
                        content_type,
                    )
                },
                data={
                    "language_code": language_code,
                    "format": "transcribe",
                },
                timeout=60,
            )

            if not response.ok:
                logger.warning("Prisma HTTP status: %s", response.status_code)
                logger.warning("Prisma response: %s", response.text[:1000])
                raise HTTPException(
                    status_code=502,
                    detail=f"Prisma transcription failed (HTTP {response.status_code}).",
                )

            result = response.json()
            transcript = result.get("transcript", "").strip()

            if not transcript:
                raise HTTPException(
                    status_code=502,
                    detail="Prisma returned an empty transcript.",
                )

            return transcript

        except requests.RequestException as exc:
            logger.error("Prisma connection error: %s", str(exc))
            raise HTTPException(
                status_code=502,
                detail="Could not connect to Prisma.",
            ) from exc


def _build_evon_stt_provider() -> Optional[STTProvider]:
    api_key = os.getenv("EVON_API_KEY")
    base_url = os.getenv("EVON_STT_BASE_URL", "").strip()
    if not api_key or not base_url:
        return None
    return EvonSTTProvider(api_key=api_key, base_url=base_url)


def _build_prisma_provider() -> Optional[STTProvider]:
    api_key = os.getenv("PRISMA_API_KEY") or os.getenv("GNANI_API_KEY")
    base_url = os.getenv("PRISMA_BASE_URL", "https://api.vachana.ai/stt/v3")
    if not api_key:
        return None
    return PrismaSTTProvider(api_key=api_key, base_url=base_url)


def convert_webm_to_wav(audio_bytes: bytes) -> bytes:
    """Convert browser-recorded WebM audio to PCM WAV."""

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    result = subprocess.run(
        [
            ffmpeg_exe,
            "-hide_banner",
            "-loglevel", "error",
            "-i", "pipe:0",
            "-f", "wav",
            "-acodec", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            "pipe:1",
        ],
        input=audio_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=30,
    )

    if result.returncode != 0:
        raise ValueError(
            "Could not convert browser audio to WAV: "
            + result.stderr.decode("utf-8", errors="replace")
        )

    return result.stdout


def create_stt_providers() -> list[STTProvider]:
    """Build a list of STT providers in priority order.

    Evon is first (primary) when configured; Prisma is second (fallback).
    Returns at least one provider if any STT API key is configured.
    """
    providers: list[STTProvider] = []

    # Evon primary
    evon = _build_evon_stt_provider()
    if evon is not None:
        providers.append(evon)

    # Prisma fallback
    prisma = _build_prisma_provider()
    if prisma is not None:
        providers.append(prisma)

    return providers


async def transcribe_audio(audio: UploadFile) -> str:
    """Transcribe an uploaded audio file using STT providers with fallback.

    Tries providers in order (Evon first, then Prisma).  If all fail,
    raises an HTTPException from the last error.
    """
    if not audio.filename:
        raise HTTPException(status_code=400, detail="Audio filename is required.")

    audio_bytes = await audio.read()

    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Audio file is empty.")

    providers = create_stt_providers()
    if not providers:
        raise HTTPException(
            status_code=503,
            detail="No STT provider is configured.",
        )

    filename = audio.filename.lower()

    if filename.endswith(".webm"):
        try:
            audio_bytes = convert_webm_to_wav(audio_bytes)
        except (ValueError, subprocess.TimeoutExpired) as exc:
            raise HTTPException(
                status_code=400,
                detail="Could not convert browser recording to WAV.",
            ) from exc

        filename = "recording.wav"
        content_type = "audio/wav"

    elif filename.endswith(".mp3"):
        content_type = "audio/mpeg"

    elif filename.endswith(".wav"):
        content_type = "audio/wav"

    elif filename.endswith(".m4a"):
        content_type = "audio/mp4"

    elif filename.endswith(".ogg"):
        content_type = "audio/ogg"

    else:
        raise HTTPException(
            status_code=400,
            detail="Upload an MP3, WAV, M4A, WebM, or OGG file.",
        )

    last_error: str | None = None

    for provider in providers:
        try:
            return provider.transcribe(
                audio_bytes=audio_bytes,
                filename=filename,
                content_type=content_type,
            )
        except HTTPException as exc:
            last_error = exc.detail
            logger.warning(
                "STT provider %s failed: %s", provider.name, last_error
            )
            continue

    raise HTTPException(
        status_code=502,
        detail=f"All STT providers failed. Last error: {last_error}",
    )
