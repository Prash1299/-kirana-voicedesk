
import re

from app.services.inventory import find_product


NUMBER_WORDS = {
    "one": 1, "a": 1, "ek": 1, "एक": 1,
    "do": 2, "two": 2, "दो": 2,
    "teen": 3, "three": 3, "तीन": 3,
    "char": 4, "four": 4, "चार": 4,
    "paanch": 5, "five": 5, "पांच": 5, "पाँच": 5,
    "chhe": 6, "six": 6, "छह": 6, "छे": 6,
    "saat": 7, "seven": 7, "सात": 7,
    "aath": 8, "eight": 8, "आठ": 8,
    "nau": 9, "nine": 9, "नौ": 9,
    "das": 10, "ten": 10, "दस": 10,
}

UNIT_WORDS = {
    "kilo": "kg",
    "kg": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "किलो": "kg",
    "किलोग्राम": "kg",
    "किलो그램": "kg",
    "gram": "g",
    "grams": "g",
    "ग्राम": "g",
    "litre": "litre",
    "liter": "litre",
    "litres": "litre",
    "liters": "litre",
    "लीटर": "litre",
    "packet": "packet",
    "packets": "packet",
    "pack": "packet",
    "पैकेट": "packet",
    "पैकेट्स": "packet",
}

HINDI_WORDS = {
    "आटा": "atta",
    "मैगी": "maggi",
    "चीनी": "chini",
    "चावल": "chawal",
    "चाय": "chai",
    "दूध": "doodh",
    "और": "aur",
    "ऐड": "add",
    "जोड़ो": "jodo",
    "जोड़": "jodo",
    "करो": "karo",
    "कर": "kar",
    "दो": "do",
    "एक": "ek",
    "तीन": "teen",
    "चार": "char",
    "पाँच": "paanch",
    "पांच": "paanch",
    "छह": "chhe",
    "सात": "saat",
    "आठ": "aath",
    "नौ": "nau",
    "दस": "das",
}

DEVANAGARI_DIGITS = str.maketrans(
    "०१२३४५६७८९", "0123456789"
)


def normalize_text(text: str) -> str:
    text = text.lower().translate(DEVANAGARI_DIGITS)
    text = re.sub(r"[,.!?।,;:]", " ", text)

    return " ".join(
        HINDI_WORDS.get(token, token)
        for token in text.split()
    )


def _number(token: str):
    token = token.lower().strip()

    if token in NUMBER_WORDS:
        return float(NUMBER_WORDS[token])

    try:
        value = float(token)
        return value if value > 0 else None
    except ValueError:
        return None


def parse_order_text(text: str, db=None):
    normalized = normalize_text(text)
    tokens = normalized.split()

    results = []
    used = set()

    for i, token in enumerate(tokens):
        product = find_product(db, token) if db else find_product(None, token)

        if not product or product["id"] in used:
            continue

        quantity = None
        unit = product["unit"]
        needs_confirmation = False

        # Look back across number + unit + product,
        # e.g. "2 kilo atta", "do kilo atta",
        # "3 kare atta", or "ek packet maggi".
        start = max(0, i - 3)
        preceding = tokens[start:i]

        # Do not cross a conjunction: it usually separates items.
        if "aur" in preceding:
            preceding = preceding[preceding.index("aur") + 1:]

        number_index = None

        for j in range(len(preceding) - 1, -1, -1):
            candidate = _number(preceding[j])
            if candidate is not None:
                quantity = candidate
                number_index = j
                break

        if quantity is None:
            # Don't silently assume quantity 1 when it is missing.
            quantity = 1.0
            needs_confirmation = True
        elif number_index is not None:
            between = preceding[number_index + 1:]

            if between:
                recognized_units = [
                    UNIT_WORDS[word]
                    for word in between
                    if word in UNIT_WORDS
                ]

                if recognized_units:
                    unit = recognized_units[-1]
                else:
                    # ASR may have misrecognized the unit.
                    # Preserve the number but ask the shopkeeper.
                    needs_confirmation = True
            elif i + 1 < len(tokens) and tokens[i + 1] in UNIT_WORDS:
                unit = UNIT_WORDS[tokens[i + 1]]

        if unit != product["unit"]:
            needs_confirmation = True
            line_total = None
        else:
            line_total = round(
                quantity * product["price"], 2
            )

        results.append({
            "product": product["display_name"],
            "product_id": product["id"],
            "quantity": quantity,
            "unit": unit,
            "matched_inventory_unit": product["unit"],
            "unit_mismatch": unit != product["unit"],
            "unit_price": product["price"],
            "line_total": line_total,
            "needs_confirmation": needs_confirmation,
        })

        used.add(product["id"])

    total = round(
        sum(
            item["line_total"] or 0
            for item in results
        ),
        2,
    )

    needs_clarification = (
        not results
        or any(
            item["needs_confirmation"]
            for item in results
        )
    )

    return {
        "intent": "add_items_to_bill" if results else "unknown",
        "items": results,
        "estimated_total": total,
        "needs_clarification": needs_clarification,
    }
