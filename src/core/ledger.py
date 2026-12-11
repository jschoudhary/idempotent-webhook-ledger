import json
import sqlite3
import uuid
from pathlib import Path

DB_PATH = Path("webhook_ledger.db")
SCHEMA_PATH = Path("src/models/schema.sql")

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.execute(
            "INSERT OR IGNORE INTO accounts (account_id, balance_cents, currency) VALUES (?, ?, ?)" ,
            ("acct_merchant_01", 0, "USD"),
        )

def process_payment_event(event: dict) -> tuple[int, dict]:
    event_id = event["event_id"]
    payment_id = event["payment_id"]
    account_id = event.get("account_id", "acct_merchant_01")
    amount_cents = int(event["amount_cents"])

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT response_payload FROM idempotency_keys WHERE event_id = ?", (event_id,)
        ).fetchone()
        if existing:
            conn.commit()
            return 200, json.loads(existing["response_payload"])

        entry_id = "led_" + uuid.uuid4().hex[:12]
        conn.execute(
            "INSERT INTO ledger_entries (entry_id, event_id, payment_id, account_id, amount_cents, entry_type) VALUES (?, ?, ?, ?, ?, ?)" ,
            (entry_id, event_id, payment_id, account_id, amount_cents, "CREDIT"),
        )
        conn.execute(
            "UPDATE accounts SET balance_cents = balance_cents + ?, updated_at = CURRENT_TIMESTAMP WHERE account_id = ?" ,
            (amount_cents, account_id),
        )
        response_body = {
            "status": "processed",
            "event_id": event_id,
            "ledger_entry_id": entry_id,
            "credited_cents": amount_cents,
        }
        cached_duplicate_body = {**response_body, "status": "already_processed"}
        conn.execute(
            "INSERT INTO idempotency_keys (event_id, payment_id, status, response_payload) VALUES (?, ?, ?, ?)" ,
            (event_id, payment_id, "SUCCEEDED", json.dumps(cached_duplicate_body)),
        )
        conn.commit()
        return 201, response_body
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
