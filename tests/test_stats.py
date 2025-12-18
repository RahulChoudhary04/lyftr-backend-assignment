import hmac
import hashlib
import importlib
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient


def sign(body: bytes, secret: str = "testsecret") -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "stats.db"
    monkeypatch.setenv("WEBHOOK_SECRET", "testsecret")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("LOG_LEVEL", "INFO")

    import app.config
    import app.models
    import app.main

    importlib.reload(app.config)
    importlib.reload(app.models)
    importlib.reload(app.main)

    return TestClient(app.main.app)


def seed(client: TestClient):
    base = datetime(2025, 1, 10, 9, 0, 0, tzinfo=timezone.utc)
    messages = [
        {"message_id": "s1", "from": "+11111111111", "to": "+14150000000", "ts": (base).isoformat().replace("+00:00", "Z"), "text": "first"},
        {"message_id": "s2", "from": "+11111111111", "to": "+14150000000", "ts": (base + timedelta(days=1)).isoformat().replace("+00:00", "Z"), "text": "second"},
        {"message_id": "s3", "from": "+12222222222", "to": "+14150000000", "ts": (base + timedelta(days=2)).isoformat().replace("+00:00", "Z"), "text": "third"},
    ]
    for msg in messages:
        body = json.dumps(msg).encode()
        sig = sign(body)
        res = client.post("/webhook", data=body, headers={"X-Signature": sig})
        assert res.status_code == 200


def test_stats(client):
    seed(client)
    res = client.get("/stats")
    assert res.status_code == 200
    data = res.json()
    assert data["total_messages"] == 3
    assert data["senders_count"] == 2
    assert any(item["from"] == "+11111111111" and item["count"] == 2 for item in data["messages_per_sender"])
    assert any(item["from"] == "+12222222222" and item["count"] == 1 for item in data["messages_per_sender"])
    assert data["first_message_ts"] == "2025-01-10T09:00:00Z"
    assert data["last_message_ts"] == "2025-01-12T09:00:00Z"
