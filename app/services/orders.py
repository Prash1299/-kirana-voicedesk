from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.services.inventory_models import Product
from app.services.order_models import Order, OrderItem

_MONEY_QUANTUM = Decimal("0.01")
_QUANTITY_QUANTUM = Decimal("0.0001")


class EmptyDraftError(ValueError):
    pass


class InsufficientStockError(ValueError):
    pass


def _money(value: Decimal) -> Decimal:
    return value.quantize(_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def commit_order(
    session: Session,
    session_id: str,
    draft_items: list[dict],
) -> tuple[Order, bool]:
    existing = session.scalar(
        select(Order).where(Order.session_id == session_id)
    )
    if existing is not None:
        return existing, True

    if not draft_items:
        raise EmptyDraftError("There is no order draft to confirm.")

    # Validate stock and deduct before creating the order.
    for item in draft_items:
        product = session.scalar(
            select(Product).where(Product.id == item["product_id"])
        )
        if product is None:
            raise ValueError(f"Product not found: {item['product_id']}")
        quantity = Decimal(str(item["quantity"])).quantize(
            _QUANTITY_QUANTUM, rounding=ROUND_HALF_UP
        )
        if product.stock < quantity:
            raise InsufficientStockError(
                f"Insufficient stock for {product.display_name}. "
                f"Available: {product.stock} {product.unit}, requested: {quantity}."
            )
        product.stock -= quantity

    order = Order(session_id=session_id, status="confirmed", total_amount=0)
    total = Decimal("0.00")

    for item in draft_items:
        quantity = Decimal(str(item["quantity"])).quantize(
            _QUANTITY_QUANTUM,
            rounding=ROUND_HALF_UP,
        )
        unit_price = _money(Decimal(str(item["unit_price"])))
        line_total = _money(quantity * unit_price)
        total += line_total
        order.items.append(
            OrderItem(
                product_id=item["product_id"],
                product_name=item["product_name"],
                product_display_name=item["product"],
                quantity=quantity,
                unit=item["unit"],
                unit_price=unit_price,
                line_total=line_total,
            )
        )

    order.total_amount = _money(total)
    session.add(order)

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        existing = session.scalar(
            select(Order).where(Order.session_id == session_id)
        )
        if existing is None:
            raise
        return existing, True

    session.refresh(order)
    return order, False


def serialize_order(order: Order, already_confirmed: bool) -> dict:
    return {
        "order_id": order.id,
        "session_id": order.session_id,
        "status": order.status,
        "created_at": order.created_at.isoformat(),
        "total": float(order.total_amount),
        "already_confirmed": already_confirmed,
        "items": [
            {
                "product_id": item.product_id,
                "product_name": item.product_name,
                "product": item.product_display_name,
                "quantity": float(item.quantity),
                "unit": item.unit,
                "unit_price": float(item.unit_price),
                "line_total": float(item.line_total),
            }
            for item in order.items
        ],
    }
