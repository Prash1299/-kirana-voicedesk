import asyncio
import base64
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

logger = logging.getLogger("kirana_voicedesk")

# Configure basic logging if not already configured.
if not logging.getLogger().handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

from app.services.database import Base, create_database_engine, get_db
from app.services.inventory import find_product, list_inventory, seed_inventory
from app.services.order_drafts import (
    DraftValidationError,
    build_preview,
    clear_draft,
    get_draft,
    save_draft,
    validate_model_items,
)
from app.services.orders import (
    EmptyDraftError,
    InsufficientStockError,
    commit_order,
    serialize_order,
)
from app.services.parser import parse_order_text
from app.services.reasoning import ReasoningError, interpret_order
from app.services.stt import transcribe_audio
from app.services.tts import synthesize_speech


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine = create_database_engine()
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        seed_inventory(db)
    app.state.session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(
    title="Kirana VoiceDesk API",
    description="Voice-first billing and inventory assistant for Indian kirana shops.",
    version="0.1.0",
    lifespan=lifespan,
)

# Tighten this list to your deployed frontend origin before production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TextCommand(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    language: Literal["hi", "en", "hinglish"] = "hinglish"
    session_id: str | None = Field(default=None, max_length=100)


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    language: str = "hi-IN"


class OrderConfirmRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)


@app.get("/")
def root():
    return {"app": "Kirana VoiceDesk", "status": "running", "version": "0.1.0"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/inventory")
def inventory(db: Session = Depends(get_db)):
    return {"items": list_inventory(db)}


@app.get("/api/inventory/{product_name}")
def inventory_item(product_name: str, db: Session = Depends(get_db)):
    item = find_product(db, product_name)
    if item is None:
        return {"found": False, "message": "Product not found in demo inventory."}
    return {"found": True, "item": item}


@app.get("/api/orders")
def list_orders(
    db: Session = Depends(get_db),
    limit: int = 50,
    offset: int = 0,
):
    from sqlalchemy import select
    from app.services.order_models import Order

    stmt = (
        select(Order)
        .order_by(Order.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    orders = db.scalars(stmt).all()
    return {
        "orders": [
            {
                "order_id": o.id,
                "session_id": o.session_id,
                "status": o.status,
                "total": float(o.total_amount),
                "created_at": o.created_at.isoformat(),
            }
            for o in orders
        ],
        "limit": limit,
        "offset": offset,
    }


@app.get("/api/orders/{order_id}")
def get_order(order_id: int, db: Session = Depends(get_db)):
    from sqlalchemy import select
    from app.services.order_models import Order

    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    return serialize_order(order, already_confirmed=True)


@app.post("/api/orders/confirm")
def confirm_order(
    request: OrderConfirmRequest,
    db: Session = Depends(get_db),
):
    try:
        order, already_confirmed = commit_order(
            db,
            request.session_id,
            get_draft(db, request.session_id),
        )
    except EmptyDraftError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except InsufficientStockError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    clear_draft(db, request.session_id)
    return serialize_order(order, already_confirmed)


def process_order_utterance(
    text: str, session_id: str, session_factory
) -> dict:
    """
    Interpret one utterance against the current draft.

    This function only prepares a preview. It never commits a sale or
    changes inventory stock.
    """
    with session_factory() as db:
        current_items = get_draft(db, session_id)

        try:
            result = interpret_order(
                transcript=text,
                current_items=[
                    {
                        "product_query": item["product_name"],
                        "quantity": item["quantity"],
                        "unit": item["unit"],
                    }
                    for item in current_items
                ],
                inventory_catalog=list_inventory(db),
            )

            logger.info("LLM reasoning succeeded")

            if result["intent"] == "question":
                return {
                    "session_id": session_id,
                    "transcript": text,
                    "parsed": build_preview(current_items),
                    "reply": result.get("reply") or "कृपया अपना सवाल थोड़ा और स्पष्ट करें।",
                    "needs_clarification": False,
                    "requires_confirmation": True,
                    "sale_committed": False,
                }

            if result["needs_clarification"] or result["intent"] == "clarify":
                return {
                    "session_id": session_id,
                    "transcript": text,
                    "parsed": build_preview(current_items),
                    "reply": result.get("clarification_question")
                            or "कृपया आइटम और मात्रा स्पष्ट करें।",
                    "needs_clarification": True,
                    "requires_confirmation": True,
                    "sale_committed": False,
                }

            # Validate every proposed item against the real inventory.
            validated_items = validate_model_items(db, result["items"])

            # Only save a fully validated draft. This still does NOT make a sale.
            save_draft(db, session_id, validated_items)

            return {
                "session_id": session_id,
                "transcript": text,
                "parsed": build_preview(validated_items),
                "reply": result.get("reply"),
                "needs_clarification": False,
                "requires_confirmation": True,
                "sale_committed": False,
                "note": "Preview only. No sale has been committed.",
            }

        except DraftValidationError:
            # Do not accept an unresolvable model response as an order.
            return {
                "session_id": session_id,
                "transcript": text,
                "parsed": build_preview(current_items),
                "reply": (
                    "मैं इस आइटम या यूनिट की पुष्टि नहीं कर पाया। "
                    "कृपया उपलब्ध प्रोडक्ट और मात्रा स्पष्ट करें।"
                ),
                "needs_clarification": True,
                "requires_confirmation": True,
                "sale_committed": False,
            }

        except ReasoningError:
            logger.warning(
                "ReasoningError fallback reached: %r current_items=%s",
                text,
                current_items,
            )

            # Safe fallback: recognize only explicit quantity corrections.
            import re

            correction = re.search(
                r"^\s*(\d+(?:\.\d+)?|ek|एक|do|दो|teen|तीन|चार|char)"
                r"\s*(?:kilo|kg|किलो|kilogram)?\s*"
                r"(?:kar\s*do|kardo|कर\s*दो|करदो|instead|make\s*it)\s*[.!?]*\s*$",
                text.strip(),
                flags=re.IGNORECASE,
            )

            if current_items and correction:
                number_words = {
                    "ek": 1,
                    "एक": 1,
                    "do": 2,
                    "दो": 2,
                    "teen": 3,
                    "तीन": 3,
                    "चार": 4,
                    "char": 4,
                }

                raw_quantity = correction.group(1).lower()

                quantity = (
                    float(raw_quantity)
                    if raw_quantity.replace(".", "", 1).isdigit()
                    else float(number_words[raw_quantity])
                )

                # Apply automatically only when the draft contains one item.
                if len(current_items) == 1:
                    item = current_items[0]
                    updated = dict(item)
                    updated["quantity"] = quantity
                    updated["line_total"] = round(
                        quantity * float(updated["unit_price"]), 2
                    )

                    updated["needs_confirmation"] = True

                    save_draft(db, session_id, [updated])

                    preview = build_preview([updated])
                    preview["needs_clarification"] = False

                    return {
                        "session_id": session_id,
                        "transcript": text,
                        "parsed": preview,
                        "needs_clarification": False,
                        "requires_confirmation": True,
                        "sale_committed": False,
                        "reasoning_status": "fallback_quantity_correction",
                        "note": "Rule-based correction preview only. No sale committed.",
                    }

                return {
                    "session_id": session_id,
                    "transcript": text,
                    "parsed": build_preview(current_items),
                    "reply": "किस आइटम की मात्रा बदलनी है?",
                    "needs_clarification": True,
                    "requires_confirmation": True,
                    "sale_committed": False,
                    "reasoning_status": "fallback_parser",
                }

            # Do not guess at other follow-ups when the reasoning service fails.
            if current_items:
                return {
                    "session_id": session_id,
                    "transcript": text,
                    "parsed": build_preview(current_items),
                    "reply": (
                        "ऑर्डर समझने वाली सेवा उपलब्ध नहीं है। "
                        "कृपया आइटम और मात्रा स्पष्ट करके दोबारा बोलें।"
                    ),
                    "needs_clarification": True,
                    "requires_confirmation": True,
                    "sale_committed": False,
                    "reasoning_status": "unavailable",
                }

            from app.services.parser import parse_order_text

            parsed = parse_order_text(text, db)

            # Persist a successfully parsed initial order so that
            # subsequent utterances can modify the same draft.
            if parsed.get("items") and not parsed.get("needs_clarification", True):
                catalog_by_id = {
                    product["id"]: product
                    for product in list_inventory(db)
                }

                draft_items = []

                for parsed_item in parsed["items"]:
                    product = catalog_by_id.get(parsed_item.get("product_id"))

                    if product is None:
                        # Do not save an item that cannot be matched to inventory.
                        continue

                    quantity = float(parsed_item["quantity"])
                    unit_price = float(product["price"])

                    draft_items.append({
                        "product_id": product["id"],
                        "product": product["display_name"],
                        "product_name": product["name"],
                        "quantity": quantity,
                        "unit": product["unit"],
                        "unit_price": unit_price,
                        "line_total": round(quantity * unit_price, 2),
                        "needs_confirmation": bool(
                            parsed_item.get("needs_confirmation", False)
                        ),
                        "unit_mismatch": bool(
                            parsed_item.get("unit_mismatch", False)
                        ),
                    })

                if draft_items:
                    save_draft(db, session_id, draft_items)

            return {
                "session_id": session_id,
                "transcript": text,
                "parsed": parsed,
                "needs_clarification": parsed.get("needs_clarification", True),
                "requires_confirmation": True,
                "sale_committed": False,
                "reasoning_status": "fallback_parser",
                "note": "Rule-based fallback preview only. No sale has been committed.",
            }


@app.post("/api/command/preview")
def preview_command(command: TextCommand, request: Request):
    session_id = command.session_id or str(uuid.uuid4())
    session_factory = request.app.state.session_factory
    return process_order_utterance(command.text, session_id, session_factory)


@app.post("/api/voice/transcribe")

async def voice_transcribe(audio: UploadFile = File(...)):
    transcript = await transcribe_audio(audio)

    return {
        "transcript": transcript,
        "language": "hi-IN"
    }


@app.post("/api/voice/order-preview")
async def voice_order_preview(
    audio: UploadFile = File(...),
    session_id: str | None = Form(default=None),
    request: Request = None,
):
    transcript = await transcribe_audio(audio)
    session_id = session_id or str(uuid.uuid4())
    session_factory = request.app.state.session_factory

    # Run the synchronous hosted LLM request without blocking the
    # FastAPI event loop.
    order_result = await asyncio.to_thread(
        process_order_utterance,
        transcript,
        session_id,
        session_factory,
    )

    parsed = order_result["parsed"]
    total = parsed.get("estimated_total", 0)

    if order_result.get("needs_clarification"):
        speech_text = order_result.get("reply") or (
            "मुझे आपके ऑर्डर में कुछ स्पष्ट नहीं हुआ। "
            "कृपया आइटम और मात्रा दोबारा बताएं।"
        )
    else:
        speech_text = (
            f"आपका अनुमानित कुल बिल {total} रुपये है। "
            "कृपया आइटम और मात्रा चेक करके कन्फर्म करें।"
        )

    try:
        audio_bytes = await asyncio.to_thread(
            synthesize_speech,
            text=speech_text,
            language="hi-IN",
        )
        audio_base64 = base64.b64encode(audio_bytes).decode("ascii")
        tts_status = "success"
    except Exception:
        audio_base64 = None
        tts_status = "failed"

    return {
        **order_result,
        "language": "hi-IN",
        "estimated_total": total,
        "speech_text": speech_text,
        "audio_base64": audio_base64,
        "tts_status": tts_status,
        "requires_confirmation": True,
        "sale_committed": False,
    }


@app.post("/api/tts/synthesize")
def text_to_speech(request: SpeechRequest):
    try:
        audio = synthesize_speech(
            text=request.text,
            language=request.language,
        )

        return Response(
            content=audio,
            media_type="audio/mpeg",
            headers={
                "Content-Disposition": 'inline; filename="kirana_response.mp3"',
                "Cache-Control": "no-store",
            },
        )

    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    except Exception:
        # Do not expose API keys or provider internals to the client.
        raise HTTPException(
            status_code=502,
            detail="Speech generation failed. Check the server logs.",
        )
