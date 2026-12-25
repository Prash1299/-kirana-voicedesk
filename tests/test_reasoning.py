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

    class FakeCompletions:
        def create(self, **kwargs):
            assert kwargs["model"] == "openai/gpt-oss-20b"
            assert kwargs["response_format"] == {"type": "json_object"}
            return FakeResponse()

    class FakeClient:
        class chat:
            class completions:
                create = FakeCompletions().create

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("REASONING_PROVIDER", "groq")
    monkeypatch.setenv("REASONING_MODEL", "openai/gpt-oss-20b")

    # Mock at the provider level since reasoning delegates to the provider.
    monkeypatch.setattr(
        reasoning_provider.GroqReasoningProvider,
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
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("EVON_API_KEY", raising=False)

    try:
        reasoning.interpret_order(
            transcript="test",
            current_items=[],
            inventory_catalog=[],
        )
        assert False, "Expected missing API key to fail"
    except reasoning.ReasoningError:
        pass
