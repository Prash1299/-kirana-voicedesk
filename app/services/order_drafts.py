from decimal import Decimal
from typing import Any
from sqlalchemy.orm import Session

from app.services.draft_models import Draft, DraftItem
from app.services.inventory import find_product, list_inventory


class DraftValidationError(ValueError):
    pass


def get_draft(db: Session, session_id: str) -> list[dict[str, Any]]:
    """Return the draft items for a session, or an empty list if none exists."""
    draft = db.query(Draft).filter(Draft.session_id == session_id).first()
    if not draft:
        return []
    return [_draft_item_to_dict(item) for item in draft.items]


def save_draft(
    db: Session, session_id: str, items: list[dict[str, Any]]
) -> None:
    """Persist (or replace) the draft items for a session."""
    draft = db.query(Draft).filter(Draft.session_id == session_id).first()
    if draft is None:
        draft = Draft(session_id=session_id)
        db.add(draft)
        db.flush()

    # Replace all existing items with the new set.
    db.query(DraftItem).filter(DraftItem.draft_id == draft.id).delete()
    for item in items:
        db.add(
            DraftItem(
                draft_id=draft.id,
                product_id=item["product_id"],
                product_name=item["product_name"],
                product_display_name=item["product"],
                quantity=Decimal(str(item["quantity"])),
                unit=item["unit"],
                unit_price=Decimal(str(item["unit_price"])),
                line_total=Decimal(str(item["line_total"])),
                needs_confirmation=bool(item.get("needs_confirmation", False)),
                unit_mismatch=bool(item.get("unit_mismatch", False)),
            )
        )

    db.commit()


def clear_draft(db: Session, session_id: str) -> None:
    """Remove the draft for a session if it exists."""
    draft = db.query(Draft).filter(Draft.session_id == session_id).first()
    if draft is not None:
        db.delete(draft)
        db.commit()


def _draft_item_to_dict(item: DraftItem) -> dict[str, Any]:
    return {
        "product_id": item.product_id,
        "product_name": item.product_name,
        "product": item.product_display_name,
        "quantity": float(item.quantity),
        "unit": item.unit,
        "unit_price": float(item.unit_price),
        "line_total": float(item.line_total),
        "needs_confirmation": item.needs_confirmation,
        "unit_mismatch": item.unit_mismatch,
    }


def _resolve_product(
    db: Session, query: str
) -> dict[str, Any] | None:
    """Resolve a product query string to an inventory product dict."""
    query = query.strip()
    if not query:
        return None

    product = find_product(db, query)
    if product:
        return product

    # Allow exact matches to the inventory's display name too.
    normalized = query.casefold()
    for item in list_inventory(db):
        if normalized in {
            item["name"].casefold(),
            item["display_name"].casefold(),
        }:
            return item

    return None


def validate_model_items(
    db: Session,
    model_items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Validate and enrich model-proposed items using authoritative inventory data."""
    validated = []

    for raw in model_items:
        if not isinstance(raw, dict):
            raise DraftValidationError("Invalid item format.")

        product_query = raw.get("product_query")
        quantity = raw.get("quantity")
        unit = raw.get("unit")

        if not isinstance(product_query, str):
            raise DraftValidationError("Missing product name.")

        # Reject booleans, strings, zero, negatives, NaN, and huge quantities.
        if isinstance(quantity, bool) or not isinstance(quantity, (int, float)):
            raise DraftValidationError("Invalid quantity.")
        if quantity <= 0 or quantity > 1000:
            raise DraftValidationError("Quantity is outside allowed limits.")

        product = _resolve_product(db, product_query)
        if not product:
            raise DraftValidationError(
                f"Product not found: {product_query}"
            )

        if unit != product["unit"]:
            raise DraftValidationError(
                f"Unit mismatch for {product['display_name']}."
            )

        # A model cannot supply price or stock. Those always come from
        # the authoritative inventory object.
        validated.append(
            {
                "product_id": product["id"],
                "product": product["display_name"],
                "product_name": product["name"],
                "quantity": float(quantity),
                "unit": product["unit"],
                "unit_price": float(product["price"]),
                "line_total": round(
                    float(quantity) * float(product["price"]), 2
                ),
                "needs_confirmation": False,
                "unit_mismatch": False,
            }
        )

    return validated


def build_preview(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a preview object from draft items (pure function, no DB needed)."""
    total = round(sum(item["line_total"] for item in items), 2)
    return {
        "intent": "add_items_to_bill" if items else "unknown",
        "items": items,
        "estimated_total": total,
        "needs_clarification": not bool(items),
    }
