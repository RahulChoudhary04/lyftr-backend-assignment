import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from prometheus_client import (
    Counter,
    Histogram,
    CollectorRegistry,
    CONTENT_TYPE_LATEST,
    generate_latest,
)
from sqlalchemy.orm import Session

from .config import get_settings
from .logging_utils import make_log_record, setup_logging
from .models import SessionLocal, db_ready, init_db
from .storage import get_messages, get_stats, insert_message, isoformat_z

settings = get_settings()
logger = setup_logging(settings.log_level)

app = FastAPI(title="Webhook Service", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

metrics_registry = CollectorRegistry()

http_requests = Counter(
    "http_requests",
    "HTTP requests total",
    ["path", "status"],
    registry=metrics_registry,
)
webhook_requests = Counter(
    "webhook_requests",
    "Webhook processing results",
    ["result"],
    registry=metrics_registry,
)
request_latency_ms = Histogram(
    "request_latency_ms",
    "Request latency milliseconds",
    buckets=(50, 100, 250, 500, 1000, 2500, 5000),
    registry=metrics_registry,
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class WebhookMessage(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    message_id: str = Field(..., min_length=1)
    from_msisdn: str = Field(..., alias="from", pattern=r"^\+\d+$")
    to_msisdn: str = Field(..., alias="to", pattern=r"^\+\d+$")
    ts: datetime
    text: Optional[str] = Field(None, max_length=4096)

    @field_validator("ts")
    @classmethod
    def ensure_utc_z(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("ts must include timezone")
        v = v.astimezone(timezone.utc)
        iso = v.isoformat().replace("+00:00", "Z")
        if not iso.endswith("Z"):
            raise ValueError("ts must be in UTC with Z suffix")
        return v

    @field_validator("message_id")
    @classmethod
    def non_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("message_id cannot be empty")
        return v


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    request_id = str(uuid4())
    request.state.request_id = request_id
    start = datetime.now(timezone.utc)
    response_status = 500
    try:
        response = await call_next(request)
        response_status = response.status_code
        return response
    finally:
        latency_ms = (datetime.now(timezone.utc) - start).total_seconds() * 1000
        path = request.url.path
        http_requests.labels(path=path, status=str(response_status)).inc()
        request_latency_ms.observe(latency_ms)
        log_data = make_log_record(
            level="info",
            request_id=request_id,
            method=request.method,
            path=path,
            status=response_status,
            latency_ms=latency_ms,
            message_id=getattr(request.state, "message_id", None),
            dup=getattr(request.state, "dup", None),
            result=getattr(request.state, "result", None),
        )
        logger.info("", extra=log_data)


def verify_signature(body: bytes, signature: Optional[str]) -> bool:
    expected = hmac.new(settings.webhook_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


@app.post("/webhook")
async def webhook(request: Request, db: Session = Depends(get_db)):
    raw_body = await request.body()
    signature = request.headers.get("X-Signature")
    request.state.message_id = None
    request.state.dup = False
    request.state.result = None

    if not signature or not verify_signature(raw_body, signature):
        request.state.result = "invalid_signature"
        webhook_requests.labels(result="invalid_signature").inc()
        raise HTTPException(status_code=401, detail="invalid signature")

    try:
        payload_json = json.loads(raw_body.decode("utf-8"))
    except json.JSONDecodeError:
        request.state.result = "validation_error"
        webhook_requests.labels(result="validation_error").inc()
        raise HTTPException(status_code=422, detail="Invalid JSON")

    try:
        msg = WebhookMessage.model_validate(payload_json)
    except ValidationError as e:
        request.state.result = "validation_error"
        webhook_requests.labels(result="validation_error").inc()
        return JSONResponse(status_code=422, content=json.loads(e.json()))

    request.state.message_id = msg.message_id
    success, duplicate = insert_message(
        db,
        {
            "message_id": msg.message_id,
            "from_msisdn": msg.from_msisdn,
            "to_msisdn": msg.to_msisdn,
            "ts": isoformat_z(msg.ts),
            "text": msg.text,
        },
    )
    request.state.dup = duplicate
    if duplicate:
        request.state.result = "duplicate"
        webhook_requests.labels(result="duplicate").inc()
    else:
        request.state.result = "created"
        webhook_requests.labels(result="created").inc()
    return {"status": "ok"}


@app.get("/messages")
def list_messages(
    *,
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    from_: Optional[str] = Query(None, alias="from"),
    since: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
):
    data, total = get_messages(
        db, limit=limit, offset=offset, from_msisdn=from_, since=since, q=q
    )
    return {"data": data, "total": total, "limit": limit, "offset": offset}


@app.get("/stats")
def stats(db: Session = Depends(get_db)):
    return get_stats(db)


@app.get("/health/live")
def health_live():
    return {"status": "live"}


@app.get("/health/ready")
def health_ready():
    if not settings.webhook_secret:
        return JSONResponse(status_code=503, content={"status": "unready"})
    if not db_ready():
        return JSONResponse(status_code=503, content={"status": "unready"})
    return {"status": "ready"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(metrics_registry), media_type=CONTENT_TYPE_LATEST)
