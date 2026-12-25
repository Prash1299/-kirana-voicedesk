# Kirana VoiceDesk

A FastAPI and React starter for a voice-first billing and inventory assistant for small Indian shops.

## Current functionality

- Voice order preview and fictional demo inventory.
- PostgreSQL storage for confirmed orders and item/price snapshots.
- Safe preview endpoint that does **not** create a sale or change stock.

Order drafts are temporary and disappear when the backend restarts. Confirmed sales are stored in PostgreSQL. Inventory is still fictional and kept in application code.

## 1. Start PostgreSQL and create the environment

Python 3.11 or 3.12 and Docker Desktop are recommended.

### Windows PowerShell

```powershell
docker compose up -d --wait db
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

The example `.env` configures the local PostgreSQL connection. If `.env` already exists, add the `DATABASE_URL` value from `.env.example` to it; do not overwrite existing provider keys. Keep provider API keys in `.env`, not in `.env.example`.

## 2. Run the API and frontend

In the backend terminal:
```powershell
uvicorn app.main:app --reload
```

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open the frontend at http://localhost:3000 and the API docs at http://127.0.0.1:8000/docs. The API creates the `orders` and `order_items` tables on startup.

## Confirming an order

The frontend calls `POST /api/orders/confirm` only when the user confirms the preview. It sends the preview's `session_id`. Confirmation saves the order and item snapshots in one database transaction; repeating the same confirmation returns the existing order instead of creating a duplicate. Example:

```json
{
  "session_id": "the-session-id-from-the-preview"
}
```

The response includes the order ID, saved items, quantities, unit prices, line totals, and confirmation time. This implementation does not decrement inventory stock.

## Run tests

```powershell
pytest -q
```

## Future improvements

- Persist inventory and track stock movements.
- Add sales and substitution analytics from confirmed orders.
- Add schema migrations and database backup/restore.

## Safety and correctness rules

- Never execute a bill or deduct stock from a model response without showing a preview and requiring user confirmation.
- Do not let a model invent product prices or stock levels. Prices currently come from the demo inventory.
- Keep real API keys in environment variables and never send them to the browser.
- Label demo inventory and prices as fictional until replaced with real shop data.
