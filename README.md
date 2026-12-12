# Idempotent Payment & Webhook Processing Microservice

A fault-tolerant payment webhook ingestion and double-entry ledger microservice built with **Python (FastAPI)** and **SQLite**. Designed to guarantee **exactly-once financial state transitions** under network retries, duplicate webhook deliveries, and forged payloads.

---

## Why This Matters in Production

Payment providers (Stripe, Razorpay, Adyen) guarantee *at-least-once* webhook delivery. Without cryptographic verification and atomic idempotency controls, duplicate webhooks or race conditions lead to double-credited balances and corrupted audit trails.

This service solves three core fintech reliability requirements:
1. **Cryptographic Authenticity:** Verifies incoming `X-Webhook-Signature` headers with **HMAC-SHA256** and constant-time comparison (`hmac.compare_digest`), rejecting tampered or unsigned payloads with `401 Unauthorized`.
2. **Atomic Deduplication (`BEGIN IMMEDIATE`):** Acquires a database write lock before checking `idempotency_keys`, preventing concurrent duplicate requests from slipping past a check-then-act race condition.
3. **Immutable Ledger Auditability:** Credits `accounts.balance_cents` and appends an immutable record to `ledger_entries` inside a single ACID transaction, returning the cached response (`200 OK`) on subsequent retries.

---

## Request & Ledger Processing Flow

```text
POST /webhooks/provider (Raw JSON + X-Webhook-Signature)
       │
       ▼
[1] HMAC-SHA256 Signature Verification
       ├── Invalid / Missing ──► 401 Unauthorized
       └── Valid
              │
              ▼
[2] SQLite Atomic Transaction (BEGIN IMMEDIATE)
       │
       ▼
[3] Check idempotency_keys WHERE event_id = ?
       ├── Found (Duplicate) ──► COMMIT ──► 200 OK ("already_processed", cached response)
       └── New Event
              │
              ▼
[4] Insert ledger_entries + Update accounts.balance_cents + Store idempotency_keys
       │
       ▼
    COMMIT ──► 201 Created ("processed", ledger_entry_id)
```

## Full Testing Commands

### 1. Clone and Set Up Virtual Environment

```bash
git clone [https://github.com/jsjakhar/idempotent-webhook-ledger.git](https://github.com/jsjakhar/idempotent-webhook-ledger.git)
cd idempotent-webhook-ledger

python -m venv .venv

# Windows (cmd):
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install fastapi uvicorn pytest httpx

# macOS/Linux:
# .venv/bin/python -m pip install --upgrade pip
# .venv/bin/python -m pip install fastapi uvicorn pytest httpx
```

### 2. Run Automated Tests (`pytest`)

```bash
.venv\Scripts\python.exe -m pytest -v
```

### 3. Start the FastAPI Server

```bash
.venv\Scripts\python.exe -m uvicorn src.main:app --reload --port 8000
```

### 4. Test Signature Rejection, First Delivery, Duplicate Replay, and Ledger State

Keep the server running in Terminal 1, then run this verification command in Terminal 2:

```bash
.venv\Scripts\python.exe -c "import hmac, hashlib, httpx; secret=b'dev_secret_key_123'; body=b'{\"event_id\":\"evt_demo_01\",\"payment_id\":\"pay_demo_01\",\"account_id\":\"acct_merchant_01\",\"amount_cents\":5000}'; sig=hmac.new(secret, body, hashlib.sha256).hexdigest(); print('Invalid sig:', httpx.post('[http://127.0.0.1:8000/webhooks/provider](http://127.0.0.1:8000/webhooks/provider)', content=body, headers={'Content-Type':'application/json','X-Webhook-Signature':'invalid_sig'}).status_code); r1=httpx.post('[http://127.0.0.1:8000/webhooks/provider](http://127.0.0.1:8000/webhooks/provider)', content=body, headers={'Content-Type':'application/json','X-Webhook-Signature':sig}); print('First call:', r1.status_code, r1.json()); r2=httpx.post('[http://127.0.0.1:8000/webhooks/provider](http://127.0.0.1:8000/webhooks/provider)', content=body, headers={'Content-Type':'application/json','X-Webhook-Signature':sig}); print('Duplicate call:', r2.status_code, r2.json()); ledger=httpx.get('[http://127.0.0.1:8000/ledger/acct_merchant_01](http://127.0.0.1:8000/ledger/acct_merchant_01)'); print('Ledger:', ledger.status_code, ledger.json())"
```

### 5. Check Health & Ledger in Browser

* **Health check:** `http://127.0.0.1:8000/health`
* **Ledger view:** `http://127.0.0.1:8000/ledger/acct_merchant_01`
* **OpenAPI docs:** `http://127.0.0.1:8000/docs`
