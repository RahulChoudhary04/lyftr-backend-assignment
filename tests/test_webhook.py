import hmac
import hashlib
import importlib
import json

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "webhook.db"
    monkeypatch.setenv("WEBHOOK_SECRET", "testsecret")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("LOG_LEVEL", "INFO")

    # Reload modules to pick up new env
    import app.config
    import app.models
    import app.main

    importlib.reload(app.config)
    importlib.reload(app.models)
    importlib.reload(app.main)

    return TestClient(app.main.app)


def sign(body: bytes, secret: str = "testsecret") -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_invalid_signature_returns_401(client):
    payload = {
        "message_id": "m1",
        "from": "+11111111111",
        "to": "+12222222222",
        "ts": "2025-01-15T10:00:00Z",
        "text": "hello",
    }
    body = json.dumps(payload).encode()
    res = client.post("/webhook", data=body, headers={"X-Signature": "bad"})
    assert res.status_code == 401
    assert res.json() == {"detail": "invalid signature"}


def test_validation_error_returns_422(client):
    payload = {"message_id": "", "from": "bad", "to": "+1", "ts": "not-date"}
    body = json.dumps(payload).encode()
    sig = sign(body)
    res = client.post("/webhook", data=body, headers={"X-Signature": sig})
    assert res.status_code == 422


def test_success_and_duplicate_ok(client):
    payload = {
        "message_id": "m2",
        "from": "+11111111111",
        "to": "+12222222222",
        "ts": "2025-01-15T10:00:00Z",
        "text": "hi",
    }
    body = json.dumps(payload).encode()
    sig = sign(body)

    first = client.post("/webhook", data=body, headers={"X-Signature": sig})
    assert first.status_code == 200
    assert first.json() == {"status": "ok"}

    second = client.post("/webhook", data=body, headers={"X-Signature": sig})
    assert second.status_code == 200
    assert second.json() == {"status": "ok"}

    # ensure only one stored
    res = client.get("/messages")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert len(data["data"]) == 1
    assert data["data"][0]["message_id"] == "m2"
