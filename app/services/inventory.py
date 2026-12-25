from decimal import Decimal
from typing import Any, Optional
from sqlalchemy.orm import Session

from app.services.inventory_models import Product, ProductAlias

# Fallback in-memory data used when no DB session is provided (e.g., tests).
_FALLBACK_INVENTORY = [
    {
        "id": "rice-1",
        "name": "rice",
        "display_name": "Rice / Chawal",
        "unit": "kg",
        "price": 50.0,
        "stock": 30,
    },
    {
        "id": "flour-1",
        "name": "atta",
        "display_name": "Wheat flour / Aata",
        "unit": "kg",
        "price": 45.0,
        "stock": 25,
    },
    {
        "id": "sugar-1",
        "name": "sugar",
        "display_name": "Sugar / Cheeni",
        "unit": "kg",
        "price": 44.0,
        "stock": 20,
    },
    {
        "id": "tea-1",
        "name": "tea",
        "display_name": "Tea / Chai",
        "unit": "packet",
        "price": 120.0,
        "stock": 15,
    },
    {
        "id": "milk-1",
        "name": "milk",
        "display_name": "Milk / Doodh",
        "unit": "litre",
        "price": 64.0,
        "stock": 18,
    },
    {
        "id": "noodles-1",
        "name": "maggi",
        "display_name": "Instant noodles / Maggi",
        "unit": "packet",
        "price": 14.0,
        "stock": 40,
    },
]

_FALLBACK_ALIASES = {
    "chawal": "rice",
    "chaawal": "rice",
    "rice": "rice",
    "aata": "atta",
    "atta": "atta",
    "flour": "atta",
    "wheat flour": "atta",
    "chini": "sugar",
    "cheeni": "sugar",
    "sugar": "sugar",
    "chai": "tea",
    "tea": "tea",
    "doodh": "milk",
    "dudh": "milk",
    "milk": "milk",
    "maggi": "maggi",
    "noodles": "maggi",
}


def _fallback_find_product(name: str) -> Optional[dict[str, Any]]:
    key = _FALLBACK_ALIASES.get(name.lower().strip(), name.lower().strip())
    for item in _FALLBACK_INVENTORY:
        if item["name"] == key:
            return item
    return None


def _fallback_list_inventory() -> list[dict[str, Any]]:
    return list(_FALLBACK_INVENTORY)


# Seed data used to populate the database on first startup.
SEED_INVENTORY = [
    {
        "id": "rice-1",
        "name": "rice",
        "display_name": "Rice / Chawal",
        "unit": "kg",
        "price": 50.0,
        "stock": 30,
        "aliases": ["chawal", "chaawal", "rice"],
    },
    {
        "id": "flour-1",
        "name": "atta",
        "display_name": "Wheat flour / Aata",
        "unit": "kg",
        "price": 45.0,
        "stock": 25,
        "aliases": ["aata", "atta", "flour", "wheat flour"],
    },
    {
        "id": "sugar-1",
        "name": "sugar",
        "display_name": "Sugar / Cheeni",
        "unit": "kg",
        "price": 44.0,
        "stock": 20,
        "aliases": ["chini", "cheeni", "sugar"],
    },
    {
        "id": "tea-1",
        "name": "tea",
        "display_name": "Tea / Chai",
        "unit": "packet",
        "price": 120.0,
        "stock": 15,
        "aliases": ["chai", "tea"],
    },
    {
        "id": "milk-1",
        "name": "milk",
        "display_name": "Milk / Doodh",
        "unit": "litre",
        "price": 64.0,
        "stock": 18,
        "aliases": ["doodh", "dudh", "milk"],
    },
    {
        "id": "noodles-1",
        "name": "maggi",
        "display_name": "Instant noodles / Maggi",
        "unit": "packet",
        "price": 14.0,
        "stock": 40,
        "aliases": ["maggi", "noodles"],
    },
]


def seed_inventory(db: Session) -> None:
    """Seed the products table with demo data if it is empty."""
    existing = db.query(Product).first()
    if existing is not None:
        return

    for item in SEED_INVENTORY:
        product = Product(
            id=item["id"],
            name=item["name"],
            display_name=item["display_name"],
            unit=item["unit"],
            price=Decimal(str(item["price"])),
            stock=Decimal(str(item["stock"])),
        )
        db.add(product)
        db.flush()
        for alias in item["aliases"]:
            db.add(ProductAlias(alias=alias.lower(), product_id=product.id))

    db.commit()


def list_inventory(db: Optional[Session] = None) -> list[dict[str, Any]]:
    """Return all products from the database, or fallback data if no db."""
    if db is None:
        return _fallback_list_inventory()
    products = db.query(Product).all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "display_name": p.display_name,
            "unit": p.unit,
            "price": float(p.price),
            "stock": float(p.stock),
        }
        for p in products
    ]


def find_product(
    db: Optional[Session], name: str
) -> Optional[dict[str, Any]]:
    """Find a product by name or alias. Returns a dict or None."""
    key = name.lower().strip()
    if not key:
        return None

    if db is None:
        return _fallback_find_product(name)

    # Check aliases first.
    alias = (
        db.query(ProductAlias)
        .filter(ProductAlias.alias == key)
        .first()
    )
    if alias is not None:
        product = (
            db.query(Product).filter(Product.id == alias.product_id).first()
        )
        if product is not None:
            return _product_to_dict(product)

    # Fall back to matching by product name directly.
    product = db.query(Product).filter(Product.name == key).first()
    if product is not None:
        return _product_to_dict(product)

    return None


def _product_to_dict(p: Product) -> dict[str, Any]:
    return {
        "id": p.id,
        "name": p.name,
        "display_name": p.display_name,
        "unit": p.unit,
        "price": float(p.price),
        "stock": float(p.stock),
    }


def canonical_product_names(db: Session) -> list[str]:
    """Return all known alias strings for a product."""
    aliases = db.query(ProductAlias).all()
    return [a.alias for a in aliases]
