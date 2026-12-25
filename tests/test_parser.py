
from app.services.parser import parse_order_text


def test_hindi_order():
    result = parse_order_text(
        "2 किलो आटा और एक पैकेट मैगी ऐड कर दो"
    )

    assert result["items"][0]["quantity"] == 2
    assert result["items"][1]["quantity"] == 1
    assert result["estimated_total"] == 104
    assert result["needs_clarification"] is False


def test_asr_misrecognized_unit_keeps_quantity():
    result = parse_order_text(
        "2 किलो चीनी और 3 करे आटा कन्फर्म कर दूँ"
    )

    atta = next(
        item for item in result["items"]
        if item["product_id"] == "flour-1"
    )

    assert atta["quantity"] == 3
    assert atta["needs_confirmation"] is True


def test_missing_quantity_requires_confirmation():
    result = parse_order_text("atta")

    assert result["items"][0]["quantity"] == 1
    assert result["needs_clarification"] is True
