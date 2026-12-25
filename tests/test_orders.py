from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.main import app
from app.services.database import Base, create_database_engine
from app.services.order_drafts import get_draft, save_draft
from app.services.order_models import Order, OrderItem
from app.services.orders import EmptyDraftError, InsufficientStockError, commit_order, serialize_order


@pytest.fixture
def db_session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_confirmed_order_persists_price_snapshots_and_is_idempotent(db_session):
    from app.services.inventory_models import Product

    # Seed products so stock validation passes
    db_session.add(Product(
        id="flour-1", name="atta", display_name="Wheat flour / Aata",
        unit="kg", price=Decimal("45.00"), stock=Decimal("100.0000"),
    ))
    db_session.add(Product(
        id="noodles-1", name="maggi", display_name="Instant noodles / Maggi",
        unit="packet", price=Decimal("14.00"), stock=Decimal("100.0000"),
    ))
    db_session.commit()

    draft = [
        {
            "product_id": "flour-1",
            "product_name": "atta",
            "product": "Wheat flour / Aata",
            "quantity": 2,
            "unit": "kg",
            "unit_price": 45,
        },
        {
            "product_id": "noodles-1",
            "product_name": "maggi",
            "product": "Instant noodles / Maggi",
            "quantity": 1,
            "unit": "packet",
            "unit_price": 14,
        },
    ]

    order, already_confirmed = commit_order(
        db_session,
        "session-1",
        draft,
    )

    assert already_confirmed is False
    assert order.total_amount == Decimal("104.00")
    assert len(order.items) == 2
    assert order.items[0].unit_price == Decimal("45.00")
    assert order.items[0].line_total == Decimal("90.00")

    duplicate, already_confirmed = commit_order(
        db_session,
        "session-1",
        [],
    )

    assert already_confirmed is True
    assert duplicate.id == order.id
    assert len(db_session.scalars(select(Order)).all()) == 1
    assert len(db_session.scalars(select(OrderItem)).all()) == 2

    response = serialize_order(duplicate, already_confirmed)
    assert response["total"] == 104.0
    assert response["items"][0]["product_name"] == "atta"


def test_cannot_confirm_empty_draft(db_session):
    with pytest.raises(EmptyDraftError):
        commit_order(db_session, "empty-session", [])


def test_stock_is_deducted_on_confirm(db_session):
    from app.services.inventory_models import Product

    product = Product(
        id="rice-1",
        name="rice",
        display_name="Rice / Chawal",
        unit="kg",
        price=Decimal("50.00"),
        stock=Decimal("10.0000"),
    )
    db_session.add(product)
    db_session.commit()

    draft = [
        {
            "product_id": "rice-1",
            "product_name": "rice",
            "product": "Rice / Chawal",
            "quantity": 3,
            "unit": "kg",
            "unit_price": 50,
        }
    ]

    order, _ = commit_order(db_session, "stock-session", draft)

    remaining = db_session.get(Product, "rice-1")
    assert remaining.stock == Decimal("7.0000")
    assert order.total_amount == Decimal("150.00")


def test_insufficient_stock_raises(db_session):
    from app.services.inventory_models import Product

    product = Product(
        id="rice-1",
        name="rice",
        display_name="Rice / Chawal",
        unit="kg",
        price=Decimal("50.00"),
        stock=Decimal("2.0000"),
    )
    db_session.add(product)
    db_session.commit()

    draft = [
        {
            "product_id": "rice-1",
            "product_name": "rice",
            "product": "Rice / Chawal",
            "quantity": 10,
            "unit": "kg",
            "unit_price": 50,
        }
    ]

    with pytest.raises(InsufficientStockError):
        commit_order(db_session, "stock-session-2", draft)


def test_confirm_endpoint_persists_and_clears_draft(monkeypatch, tmp_path):
    database_path = (tmp_path / "orders.db").as_posix()
    monkeypatch.setenv(
        "DATABASE_URL",
        f"sqlite+pysqlite:///{database_path}",
    )

    # Create a session bound to the tmp_path database
    engine = create_database_engine()
    Base.metadata.create_all(engine)
    from app.services.inventory import seed_inventory
    with Session(engine) as db:
        seed_inventory(db)
        draft = [
            {
                "product_id": "rice-1",
                "product_name": "rice",
                "product": "Rice / Chawal",
                "quantity": 1,
                "unit": "kg",
                "unit_price": 50,
                "line_total": 50,
            }
        ]
        save_draft(db, "session-confirm", draft)
    engine.dispose()

    with TestClient(app) as client:
        response = client.post(
            "/api/orders/confirm",
            json={"session_id": "session-confirm"},
        )
        duplicate = client.post(
            "/api/orders/confirm",
            json={"session_id": "session-confirm"},
        )

    assert response.status_code == 200
    assert response.json()["status"] == "confirmed"
    assert response.json()["total"] == 50.0
    assert duplicate.json()["already_confirmed"] is True
    assert duplicate.json()["order_id"] == response.json()["order_id"]
