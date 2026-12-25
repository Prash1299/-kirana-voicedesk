import json
import logging
import os
from typing import Any

from openai import OpenAI
from dotenv import load_dotenv
load_dotenv()

from app.services.reasoning_provider import (
    GroqReasoningProvider,
    ReasoningError,
    interpret_order_with_fallback,
)

logger = logging.getLogger("kirana_voicedesk.reasoning")

SYSTEM_PROMPT = GroqReasoningProvider.SYSTEM_PROMPT


def _groq_client() -> OpenAI:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ReasoningError("GROQ_API_KEY is not configured.")

    return OpenAI(
        api_key=api_key,
        base_url="https://api.groq.com/openai/v1",
        timeout=15.0,
        max_retries=1,
    )


def interpret_order(
    transcript: str,
    current_items: list[dict[str, Any]],
    inventory_catalog: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Interpret one utterance against the current draft using the configured
    reasoning provider with optional fallback.

    This function never writes to inventory.
    """
    return interpret_order_with_fallback(
        transcript=transcript,
        current_items=current_items,
        inventory_catalog=inventory_catalog,
    )
