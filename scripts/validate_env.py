#!/usr/bin/env python3
"""Validate that all required environment variables are set before startup.

Run this before launching the application to catch missing configuration
early. Exits with a non-zero status if any required variable is missing.
"""

import os
import sys
from pathlib import Path

# Load .env if it exists
env_path = Path(__file__).resolve().parents[1] / ".env"
if env_path.exists():
    try:
        from dotenv import load_dotenv
        load_dotenv(env_path, override=False)
    except ImportError:
        pass  # python-dotenv not installed; rely on existing env vars


REQUIRED = [
    ("DATABASE_URL", "Database connection string (SQLite or PostgreSQL)"),
    ("EVON_API_KEY", "Evon unified API key (STT, TTS, and reasoning)"),
    ("EVON_BASE_URL", "Evon API base URL"),
    ("EVON_STT_BASE_URL", "Evon STT endpoint base URL"),
    ("EVON_TTS_BASE_URL", "Evon TTS endpoint base URL"),
    ("EVON_MODEL_NAME", "Evon reasoning model name"),
]

OPTIONAL = [
    ("EVON_MODE", "enabled", "Evon provider mode (enabled/disabled)"),
    ("PRISMA_API_KEY", "", "Gnani Prisma STT API key (fallback)"),
    ("PRISMA_BASE_URL", "https://api.vachana.ai/stt/v3", "Gnani Prisma STT base URL"),
    ("TIMBRE_API_KEY", "", "Gnani Timbre TTS API key (fallback)"),
    ("TIMBRE_BASE_URL", "https://api.vachana.ai/api/v1/tts/inference", "Gnani Timbre TTS base URL"),
    ("GROQ_API_KEY", "", "Groq reasoning API key (fallback)"),
    ("REASONING_PROVIDER", "evon", "Reasoning provider (evon or groq)"),
    ("REASONING_MODEL", "evon-reasoning-1", "Reasoning model name"),
]

MISSING = []

print("=" * 60)
print("Kirana VoiceDesk — Environment Validation")
print("=" * 60)
print()

for key, description in REQUIRED:
    value = os.getenv(key)
    if not value:
        MISSING.append(key)
        print(f"  [MISSING] {key}")
        print(f"            {description}")
    else:
        # Mask the value for security
        masked = value[:4] + "*" * (len(value) - 8) + value[-4:] if len(value) > 8 else "****"
        print(f"  [OK]      {key} = {masked}")
        print(f"            {description}")

print()

if OPTIONAL:
    print("Optional settings:")
    for key, default, description in OPTIONAL:
        value = os.getenv(key, default)
        print(f"  [OK]      {key} = {value}")
        print(f"            {description}")
    print()

if MISSING:
    print(f"ERROR: {len(MISSING)} required environment variable(s) missing.")
    print()
    print("Please set them in your .env file and try again.")
    print("See .env.example for the expected format.")
    print()
    sys.exit(1)

print("All required environment variables are configured.")
print()
