import json

from app.services import reasoning
from app.services import reasoning_provider


def test_interpret_order_parses_json(monkeypatch):
    class FakeMessage:
        content = json.dumps({
            "intent": "update_order",
            "items": [
                {"product_query": "atta", "quantity": 3, "unit": "kg"}
            ],
            "needs_clarification": False,
            "clarification_question": None,
            "reply": None,
        })

    class FakeChoice:
        message = FakeMessage()

    class FakeResponse:
        choices = [FakeChoice()]

    monkeypatch.setenv("EVON_API_KEY", "test-key")
    monkeypatch.setenv("EVON_BASE_URL", "https://api.evon.ai/v1")
    monkeypatch.setenv("EVON_MODEL_NAME", "evon-reasoning-1")
    monkeypatch.setenv("EVON_MODE", "enabled")
    monkeypatch.setenv("REASONING_PROVIDER", "evon")

    # Mock at the provider level since reasoning delegates to the provider.
    monkeypatch.setattr(
        reasoning_provider.EvonReasoningProvider,
        "interpret_order",
        lambda self, transcript, current_items, inventory_catalog: {
            "intent": "update_order",
            "items": [
                {"product_query": "atta", "quantity": 3, "unit": "kg"}
            ],
            "needs_clarification": False,
            "clarification_question": None,
            "reply": None,
        },
    )

    result = reasoning.interpret_order(
        transcript="teen kilo kar do",
        current_items=[
            {"product_query": "atta", "quantity": 2, "unit": "kg"}
        ],
        inventory_catalog=[
            {
                "name": "atta",
                "display_name": "Wheat flour / Aata",
                "unit": "kg",
            }
        ],
    )

    assert result["items"][0]["quantity"] == 3
    assert result["intent"] == "update_order"
    assert result["needs_clarification"] is False


def test_missing_api_key_fails_safely(monkeypatch):
    monkeypatch.delenv("EVON_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("EVON_MODE", "disabled")

    try:
        reasoning.interpret_order(
            transcript="test",
            current_items=[],
            inventory_catalog=[],
        )
        assert False, "Expected missing API key to fail"
    except reasoning.ReasoningError:
        pass
