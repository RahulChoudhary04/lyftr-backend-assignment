🚀 Lyftr Backend Assignment – Containerized Webhook API

A production-style backend service built with FastAPI that securely ingests WhatsApp-like webhook messages exactly once, exposes analytics, health probes, metrics, and runs fully containerized using Docker Compose. This project was implemented as part of Lyftr’s Backend Developer Assignment and is designed to mimic real-world backend engineering practices.

🧠 What This Service Does (High-Level)
- Accepts inbound webhook messages securely using HMAC-SHA256
- Guarantees idempotent processing (same message is never stored twice)
- Stores data in SQLite with deterministic pagination and filtering
- Exposes analytics on stored messages
- Provides liveness & readiness probes for production deployments
- Emits structured JSON logs suitable for log aggregation systems
- Exposes Prometheus-style metrics for observability
- Runs entirely via Docker Compose with 12-factor configuration

✨ Key Features
- 🔐 Secure Webhook Ingestion: HMAC-SHA256 signature verification; invalid/missing signatures rejected with proper HTTP semantics
- ♻️ Idempotency by Design: `message_id` is the PK; duplicates return 200 without re-insert
- 📦 Reliable Persistence: SQLite on a Docker volume; deterministic ordering `ts ASC, message_id ASC`
- 📊 Analytics: totals, unique senders, top senders, first/last timestamps
- ❤️ Health Probes: `/health/live` (process), `/health/ready` (DB + config)
- 📈 Observability: Prometheus metrics at `/metrics`; structured JSON logs with request tracing

🛠 Tech Stack
| Layer            | Technology                                   |
|------------------|----------------------------------------------|
| Language         | Python 3.11                                  |
| Framework        | FastAPI                                      |
| Database         | SQLite                                       |
| Containerization | Docker, Docker Compose                       |
| Testing          | Pytest                                       |
| Observability    | Prometheus client + JSON logs                |

⚙️ Setup & Run (Recommended: Docker)
1️⃣ Set Environment Variables
```sh
export WEBHOOK_SECRET="testsecret"
export DATABASE_URL="sqlite:////data/app.db"
export LOG_LEVEL="INFO"
```

2️⃣ Start the Service
```sh
make up
```

API: http://localhost:8000

🪟 Windows / PowerShell (Without Make)
```powershell
$env:WEBHOOK_SECRET="testsecret"
$env:DATABASE_URL="sqlite:////data/app.db"
$env:LOG_LEVEL="INFO"
docker compose up -d --build
```

❤️ Health Checks
```sh
curl http://localhost:8000/health/live
curl http://localhost:8000/health/ready
```
- `live` confirms the app process is running
- `ready` confirms DB is reachable and config is valid

🔑 Webhook Security (HMAC)
Each webhook must include `X-Signature` computed over the raw request body:
```python
signature = hex(
  HMAC_SHA256(secret=WEBHOOK_SECRET, message=raw_request_body)
)
```
Expected Behavior
- ❌ Invalid/missing signature → 401 Unauthorized
- ✅ Valid signature → processed
- ♻️ Duplicate `message_id` → 200 OK (idempotent)

Example (bash)
```sh
body='{"message_id":"m1","from":"+10000000000","to":"+20000000000","ts":"2025-01-15T10:00:00Z","text":"hi"}'
sig=$(printf "%s" "$body" | openssl dgst -sha256 -hmac "$WEBHOOK_SECRET" | awk '{print $2}')
curl -X POST http://localhost:8000/webhook \
  -H "Content-Type: application/json" \
  -H "X-Signature: $sig" \
  -d "$body"
```

📡 API Endpoints
| Method | Endpoint         | Description                      |
|--------|------------------|----------------------------------|
| POST   | /webhook         | Ingest webhook messages          |
| GET    | /messages        | List messages with paging/filter |
| GET    | /stats           | Message analytics                |
| GET    | /health/live     | Liveness probe                   |
| GET    | /health/ready    | Readiness probe                  |
| GET    | /metrics         | Prometheus-style metrics         |

📄 /messages – Pagination & Filters
- `limit` 1–100 (default 50)
- `offset` default 0
- `from` exact sender match
- `since` ISO-8601 UTC timestamp
- `q` case-insensitive substring on text
- Ordering: `ts ASC, message_id ASC`

🧪 Running Tests
- Using Docker: `make test`
- Locally: `pytest -v`

🧩 Design Decisions
- Idempotency enforced via DB primary key on `message_id`
- Signature validation uses raw request body to prevent tampering
- Deterministic pagination: `ts ASC, message_id ASC`
- Metrics kept in-process for portability (no external deps)
- JSON logs tailored for ELK/Loki ingestion

📊 Metrics & Logging
- Metrics (`/metrics`): HTTP request counters (path/status), webhook outcome counters, request latency histogram
- Logs: JSON per request with `ts, level, request_id, method, path, status, latency_ms`; webhook adds `message_id, dup, result`

🛠 Troubleshooting
- 401 Invalid Signature: recompute HMAC on raw body; verify `WEBHOOK_SECRET`
- 422 Validation: phone must be `+` + digits, `ts` must be UTC with `Z`, `text` ≤ 4096 chars
- Database: ensure `DATABASE_URL` points to writable path; Docker default is `/data/app.db`

🤖 Setup Used
VS Code + GitHub Copilot + occasional ChatGPT assistance
