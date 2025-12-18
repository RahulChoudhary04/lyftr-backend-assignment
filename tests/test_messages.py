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
    db_path = tmp_path / "messages.db"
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
    base = datetime(2025, 1, 15, 9, 0, 0, tzinfo=timezone.utc)
    msgs = [
        {"message_id": "a1", "from": "+10000000001", "to": "+14150000000", "ts": (base).isoformat().replace("+00:00", "Z"), "text": "first"},
        {"message_id": "a2", "from": "+10000000002", "to": "+14150000000", "ts": (base + timedelta(hours=1)).isoformat().replace("+00:00", "Z"), "text": "second"},
        {"message_id": "a3", "from": "+10000000001", "to": "+14150000000", "ts": (base + timedelta(hours=2)).isoformat().replace("+00:00", "Z"), "text": "searchable text"},
        {"message_id": "a4", "from": "+10000000003", "to": "+14150000000", "ts": (base + timedelta(hours=3)).isoformat().replace("+00:00", "Z"), "text": "last"},
    ]
    for msg in msgs:
        body = json.dumps(msg).encode()
        sig = sign(body)
        res = client.post("/webhook", data=body, headers={"X-Signature": sig})
        assert res.status_code == 200


def test_list_and_filters(client):
    seed(client)

    res = client.get("/messages")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 4
    assert [m["message_id"] for m in data["data"]] == ["a1", "a2", "a3", "a4"]

    res_limit = client.get("/messages", params={"limit": 2, "offset": 1})
    assert res_limit.status_code == 200
    d2 = res_limit.json()
    assert d2["limit"] == 2
    assert d2["offset"] == 1
    assert d2["total"] == 4
    assert [m["message_id"] for m in d2["data"]] == ["a2", "a3"]

    res_from = client.get("/messages", params={"from": "+10000000001"})
    assert res_from.status_code == 200
    d3 = res_from.json()
    assert d3["total"] == 2
    assert [m["message_id"] for m in d3["data"]] == ["a1", "a3"]

    res_since = client.get("/messages", params={"since": "2025-01-15T10:00:00Z"})
    assert res_since.status_code == 200
    d4 = res_since.json()
    assert [m["message_id"] for m in d4["data"]] == ["a2", "a3", "a4"]

    res_q = client.get("/messages", params={"q": "searchable"})
    assert res_q.status_code == 200
    d5 = res_q.json()
    assert d5["total"] == 1
    assert d5["data"][0]["message_id"] == "a3"
