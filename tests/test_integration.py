"""Integration tests for the full voice order pipeline.

These tests mock external providers (STT, TTS, reasoning) and verify the
end-to-end flow: voice order → preview → confirm → retrieve order history.

A file-based SQLite database is used so the app lifespan and the test
client share the same database.
"""

from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.main import app
from app.services.database import Base, create_database_engine
from app.services.inventory import seed_inventory
from app.services.inventory_models import Product
from app.services.orders import commit_order


@pytest.fixture
def db_file(tmp_path, monkeypatch):
    """Create a file-based SQLite DB and monkeypatch DATABASE_URL.

    Yields the database path so tests can create their own sessions against
    the same file that the app lifespan uses.
    """
    db_path = tmp_path / "test.db"
    database_url = f"sqlite+pysqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", database_url)

    # Create tables and seed inventory on this engine before the app
    # lifespan runs (the TestClient triggers lifespan on entry).
    engine = create_engine(database_url)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        seed_inventory(session)
    engine.dispose()

    yield db_path


@pytest.fixture
def client(db_file, monkeypatch):
    """TestClient using the monkeypatched DATABASE_URL."""
    with TestClient(app) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# Mocks for external providers
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_reasoning(monkeypatch):
    """Mock the reasoning provider to return a valid order interpretation."""

    def fake_interpret_order(transcript, current_items, inventory_catalog):
        return {
            "intent": "update_order",
            "items": [
                {"product_query": "atta", "quantity": 2, "unit": "kg"},
                {"product_query": "maggi", "quantity": 1, "unit": "packet"},
            ],
            "needs_clarification": False,
            "clarification_question": None,
            "reply": None,
        }

    import app.services.reasoning_provider as rp

    monkeypatch.setattr(rp, "interpret_order_with_fallback", fake_interpret_order)
    return fake_interpret_order


@pytest.fixture
def mock_stt(monkeypatch):
    """Mock STT to return a fixed transcript (bypasses ffmpeg entirely)."""

    async def fake_transcribe(audio):
        return "2 kilo atta aur ek maggi"

    monkeypatch.setattr("app.main.transcribe_audio", fake_transcribe)
    return fake_transcribe


@pytest.fixture
def mock_tts(monkeypatch):
    """Mock TTS to return dummy audio bytes."""

    def fake_synthesize(text, language="hi-IN"):
        return b"dummy-audio-bytes"

    monkeypatch.setattr("app.main.synthesize_speech", fake_synthesize)
    return fake_synthesize


# ---------------------------------------------------------------------------
# Integration: full voice order preview flow
# ---------------------------------------------------------------------------

def test_voice_order_preview_full_flow(client, mock_reasoning, mock_stt, mock_tts):
    """Test POST /api/voice/order-preview with mocked external services."""
    response = client.post(
        "/api/voice/order-preview",
        files={"audio": ("recording.wav", b"fake-wav-data", "audio/wav")},
        data={"session_id": "integration-session-1"},
    )

    assert response.status_code == 200, response.text
    data = response.json()

    assert data["session_id"] == "integration-session-1"
    assert data["transcript"] == "2 kilo atta aur ek maggi"
    assert data["sale_committed"] is False
    assert data["requires_confirmation"] is True
    assert "parsed" in data
    assert data["parsed"]["estimated_total"] > 0


# ---------------------------------------------------------------------------
# Integration: confirm order and retrieve from history
# ---------------------------------------------------------------------------

def test_confirm_and_retrieve_order_history(
    client, mock_reasoning, mock_stt, mock_tts
):
    """Test the full flow: preview → confirm → list orders → get order."""
    # Step 1: Create a voice order preview (creates a draft)
    client.post(
        "/api/voice/order-preview",
        files={"audio": ("recording.wav", b"fake-wav-data", "audio/wav")},
        data={"session_id": "history-session-1"},
    )

    # Step 2: Confirm the order
    confirm_response = client.post(
        "/api/orders/confirm",
        json={"session_id": "history-session-1"},
    )
    assert confirm_response.status_code == 200, confirm_response.text
    confirm_data = confirm_response.json()
    assert confirm_data["status"] == "confirmed"
    assert confirm_data["total"] > 0
    order_id = confirm_data["order_id"]

    # Step 3: List orders and verify our order appears
    list_response = client.get("/api/orders")
    assert list_response.status_code == 200
    orders = list_response.json()["orders"]
    assert any(o["order_id"] == order_id for o in orders)

    # Step 4: Get the specific order
    get_response = client.get(f"/api/orders/{order_id}")
    assert get_response.status_code == 200
    order_data = get_response.json()
    assert order_data["order_id"] == order_id
    assert order_data["status"] == "confirmed"
    assert len(order_data["items"]) >= 1


# ---------------------------------------------------------------------------
# Integration: duplicate confirmation is idempotent
# ---------------------------------------------------------------------------

def test_duplicate_confirmation_returns_same_order(
    client, mock_reasoning, mock_stt, mock_tts
):
    client.post(
        "/api/voice/order-preview",
        files={"audio": ("recording.wav", b"fake-wav-data", "audio/wav")},
        data={"session_id": "idempotent-session-1"},
    )

    # First confirmation
    resp1 = client.post(
        "/api/orders/confirm",
        json={"session_id": "idempotent-session-1"},
    )
    assert resp1.status_code == 200
    order_id_1 = resp1.json()["order_id"]
    assert resp1.json()["already_confirmed"] is False

    # Second confirmation with same session_id
    resp2 = client.post(
        "/api/orders/confirm",
        json={"session_id": "idempotent-session-1"},
    )
    assert resp2.status_code == 200
    assert resp2.json()["already_confirmed"] is True
    assert resp2.json()["order_id"] == order_id_1


# ---------------------------------------------------------------------------
# Integration: insufficient stock is rejected
# ---------------------------------------------------------------------------

def test_insufficient_stock_rejected_in_flow(
    client, mock_stt, mock_tts, monkeypatch
):
    """Test that confirming an order with insufficient stock returns 409."""

    def huge_quantity_interpret(transcript, current_items, inventory_catalog):
        return {
            "intent": "update_order",
            "items": [
                {"product_query": "rice", "quantity": 50, "unit": "kg"},
            ],
            "needs_clarification": False,
            "clarification_question": None,
            "reply": None,
        }

    monkeypatch.setattr("app.main.interpret_order", huge_quantity_interpret)

    client.post(
        "/api/voice/order-preview",
        files={"audio": ("recording.wav", b"fake-wav-data", "audio/wav")},
        data={"session_id": "stock-session-1"},
    )

    resp = client.post(
        "/api/orders/confirm",
        json={"session_id": "stock-session-1"},
    )
    assert resp.status_code == 409
    assert "stock" in resp.json()["detail"].lower()

    monkeypatch.undo()


# ---------------------------------------------------------------------------
# Unit: stock deduction on confirm
# ---------------------------------------------------------------------------

def test_stock_deducted_on_confirm(db_file):
    database_url = f"sqlite+pysqlite:///{db_file.as_posix()}"
    engine = create_engine(database_url)
    with Session(engine) as session:
        product = (
            session.query(Product).filter(Product.id == "rice-1").first()
        )
        initial_stock = product.stock

        draft = [
            {
                "product_id": "rice-1",
                "product_name": "rice",
                "product": "Rice / Chawal",
                "quantity": 3,
                "unit": "kg",
                "unit_price": 50,
                "line_total": 150,
            }
        ]

        order, _ = commit_order(session, "unit-stock-session", draft)

        session.refresh(product)
        assert product.stock == initial_stock - Decimal("3")
        assert order.total_amount == Decimal("150.00")
    engine.dispose()


# ---------------------------------------------------------------------------
# Unit: get_order returns 404 for missing order
# ---------------------------------------------------------------------------

def test_get_nonexistent_order_returns_404(client):
    resp = client.get("/api/orders/99999")
    assert resp.status_code == 404
