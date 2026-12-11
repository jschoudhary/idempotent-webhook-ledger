import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from src.core.signature import verify_hmac_signature
from src.core.ledger import init_db, process_payment_event, get_connection

WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "dev_secret_key_123")

class WebhookEvent(BaseModel):
    event_id: str = Field(..., examples=["evt_1001"])
    payment_id: str = Field(..., examples=["pay_9001"])
    account_id: str = Field(default="acct_merchant_01")
    amount_cents: int = Field(..., gt=0, examples=[5000])

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(title="Idempotent Payment Webhook Microservice", lifespan=lifespan)

@app.get("/health")
def health_check():
    return {"status": "healthy"}

@app.get("/ledger/{account_id}")
def get_ledger(account_id: str):
    with get_connection() as conn:
        acct = conn.execute("SELECT * FROM accounts WHERE account_id = ?", (account_id,)).fetchone()
        if not acct:
            raise HTTPException(status_code=404, detail="Account not found")
        entries = conn.execute("SELECT * FROM ledger_entries WHERE account_id = ? ORDER BY created_at DESC", (account_id,)).fetchall()
        return {"account": dict(acct), "entries": [dict(r) for r in entries]}

@app.post("/webhooks/provider")
async def handle_webhook(request: Request, x_webhook_signature: str = Header(default="")):
    raw_body = await request.body()
    if not verify_hmac_signature(raw_body, x_webhook_signature, WEBHOOK_SECRET):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    payload = WebhookEvent.model_validate_json(raw_body)
    status_code, body = process_payment_event(payload.model_dump())
    return JSONResponse(status_code=status_code, content=body)
