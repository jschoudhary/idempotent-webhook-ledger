import hashlib
import hmac
import json
from fastapi.testclient import TestClient
import src.core.ledger as ledger_mod
from src.main import app, WEBHOOK_SECRET


def test_signature_and_idempotency(tmp_path, monkeypatch):
    db_file = tmp_path / "test_ledger.db"
    monkeypatch.setattr(ledger_mod, "DB_PATH", db_file)
    ledger_mod.init_db()
    client = TestClient(app)

    payload = {
        "event_id": "evt_test_01",
        "payment_id": "pay_test_01",
        "account_id": "acct_merchant_01",
        "amount_cents": 2500,
    }
    raw_body = json.dumps(payload).encode("utf-8")
    valid_sig = hmac.new(
        WEBHOOK_SECRET.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()

    bad_res = client.post(
        "/webhooks/provider",
        content=raw_body,
        headers={"X-Webhook-Signature": "invalid"},
    )
    assert bad_res.status_code == 401

    first_res = client.post(
        "/webhooks/provider",
        content=raw_body,
        headers={"X-Webhook-Signature": valid_sig},
    )
    assert first_res.status_code == 201
    assert first_res.json()["status"] == "processed"

    dup_res = client.post(
        "/webhooks/provider",
        content=raw_body,
        headers={"X-Webhook-Signature": valid_sig},
    )
    assert dup_res.status_code == 200
    assert dup_res.json()["status"] == "already_processed"

    ledger_res = client.get("/ledger/acct_merchant_01")
    assert ledger_res.status_code == 200
    assert ledger_res.json()["account"]["balance_cents"] == 2500
    assert len(ledger_res.json()["entries"]) == 1