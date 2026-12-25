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
    ("PRISMA_API_KEY", "Gnani Prisma Speech-to-Text API key"),
    ("TIMBRE_API_KEY", "Gnani Timbre Text-to-Speech API key"),
    ("GROQ_API_KEY", "Groq reasoning model API key"),
]

OPTIONAL = [
    ("REASONING_PROVIDER", "groq", "Reasoning provider (groq or evon)"),
    ("REASONING_MODEL", "openai/gpt-oss-20b", "Reasoning model name"),
    ("EVON_MODE", "disabled", "Evon provider mode"),
    ("EVON_BASE_URL", "", "Evon API base URL"),
    ("EVON_API_KEY", "", "Evon API key"),
    ("EVON_MODEL_NAME", "", "Evon model name"),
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

