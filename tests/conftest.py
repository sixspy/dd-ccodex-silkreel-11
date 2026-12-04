"""测试：独立临时库。"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "test_silkreel.db"
    monkeypatch.setenv("SILKREEL_DB", str(db_path))
    import app as app_mod
    import backend.identity as identity

    app_mod._CONN = None
    identity._TOKENS.clear()
    with TestClient(app_mod.app) as c:
        yield c
    app_mod._CONN = None
    identity._TOKENS.clear()


@pytest.fixture()
def auth(client):
    r = client.post("/api/login", json={"login_name": "reeler", "password": "silk-demo"})
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def color_ids(client, auth):
    """silkreel-11 夹具：未对色批/单与已对色批/单。"""
    batches = {
        b["batch_code"]: b["id"] for b in client.get("/api/color-batches", headers=auth).json()
    }
    orders = {
        o["order_code"]: o["id"] for o in client.get("/api/color-orders", headers=auth).json()
    }
    return {
        "unmatched_batch": batches["色丝-甲-01"],
        "unmatched_order": orders["对色-甲-01"],
        "matched_batch": batches["色丝-乙-01"],
        "matched_order": orders["对色-乙-01"],
    }