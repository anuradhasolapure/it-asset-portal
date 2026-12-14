"""IHD-17: POST /api/assets/{asset_id}/retire (Available -> Retired) under SOP-Asset-01."""
import json
import logging
import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db  # noqa: E402
from app import app  # noqa: E402
from pii_guard import contains_pii_text  # noqa: E402

ASSET = {"asset_id": "AST-701", "asset_type": "Laptop", "model": "ThinkPad X1"}
URL = "/api/assets/AST-701/retire"
PII_EMAIL = "jane.doe@example.com"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    with TestClient(app) as c:
        yield c


@pytest.fixture
def available(client):
    assert client.post("/api/assets", json=ASSET).status_code == 201
    return client


def retired_rows():
    return [e for e in db.list_audit() if e["action"] == "ASSET_RETIRED"]


def status_of(client, asset_id="AST-701"):
    return client.get(f"/api/assets/{asset_id}").json()["status"]


# ---- Happy path ----

@pytest.mark.parametrize("kwargs", [{}, {"json": {}}], ids=["no-body", "empty-json"])
def test_retire_available_asset(available, kwargs):
    r = available.post(URL, **kwargs)
    assert r.status_code == 200
    body = r.json()
    assert body["asset_id"] == "AST-701" and body["status"] == "Retired"
    assert body["compliance_hold"] == "None"
    assert status_of(available) == "Retired"


def test_retire_writes_single_zero_pii_audit_row(available):
    before = len(db.list_audit())
    available.post(URL)
    assert len(db.list_audit()) == before + 1
    rows = retired_rows()
    assert len(rows) == 1
    row = rows[0]
    assert row["entity_type"] == "asset" and row["entity_id"] == "AST-701"
    assert json.loads(row["details"]) == {"from": "Available", "to": "Retired"}
    assert not contains_pii_text(json.dumps(row))
    assert available.get("/api/audit").json()[0]["action"] == "ASSET_RETIRED"


def test_audit_log_still_immutable_after_retire(available):
    available.post(URL)
    conn = db.get_conn()
    try:
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("UPDATE audit_log SET action = 'X' WHERE action = 'ASSET_RETIRED'")
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("DELETE FROM audit_log WHERE action = 'ASSET_RETIRED'")
    finally:
        conn.close()
    assert len(retired_rows()) == 1


# ---- INVALID_ASSET_ID (validated before any DB access) ----

@pytest.mark.parametrize("bad_id", ["AST-1", "AST-01", "ast-001", "XYZ-001", "AST-00A",
                                    "AST-001-X", "EMP-001", "REQ-001"])
def test_invalid_asset_id(client, monkeypatch, bad_id):
    def boom(*_a, **_k):
        raise AssertionError("DB must not be touched for a malformed asset_id")

    monkeypatch.setattr(db, "get_conn", boom)
    monkeypatch.setattr(db, "retire_asset", boom)
    r = client.post(f"/api/assets/{bad_id}/retire")
    assert r.status_code == 400
    assert r.json() == {"detail": "INVALID_ASSET_ID"}


def test_missing_asset_returns_404(client):
    r = client.post("/api/assets/AST-999/retire")
    assert r.status_code == 404 and r.json() == {"detail": "ASSET_NOT_FOUND"}
    assert retired_rows() == []


# ---- 409 COMPLIANCE_HOLD_ACTIVE / INVALID_STATUS_TRANSITION ----

def test_compliance_hold_blocks_retire(client):
    client.post("/api/assets", json={**ASSET, "compliance_hold": "Active"})
    r = client.post(URL)
    assert r.status_code == 409 and r.json() == {"detail": "COMPLIANCE_HOLD_ACTIVE"}
    assert status_of(client) == "Available"
    assert retired_rows() == []


def test_retire_allowed_after_hold_cleared(client):
    client.post("/api/assets", json={**ASSET, "compliance_hold": "Active"})
    assert client.post(URL).status_code == 409
    client.patch("/api/assets/AST-701", json={"compliance_hold": "None"})
    assert client.post(URL).status_code == 200
    assert status_of(client) == "Retired"


def test_compliance_hold_takes_precedence_over_status(client):
    client.post("/api/assets", json={**ASSET, "status": "Assigned", "compliance_hold": "Active"})
    assert client.post(URL).json() == {"detail": "COMPLIANCE_HOLD_ACTIVE"}


def test_retire_twice_is_invalid_transition(available):
    assert available.post(URL).status_code == 200
    r = available.post(URL)
    assert r.status_code == 409 and r.json() == {"detail": "INVALID_STATUS_TRANSITION"}
    assert len(retired_rows()) == 1


@pytest.mark.parametrize("status", ["Assigned", "Provisioned", "In Repair"])
def test_non_available_status_is_invalid_transition(client, status):
    client.post("/api/assets", json={**ASSET, "status": status})
    r = client.post(URL)
    assert r.status_code == 409 and r.json() == {"detail": "INVALID_STATUS_TRANSITION"}
    assert status_of(client) == status
    assert retired_rows() == []


def test_provisioned_via_lifecycle_cannot_be_retired(available):
    available.post("/api/requests", json={"request_id": "REQ-701", "asset_id": "AST-701"})
    available.post("/api/requests/REQ-701/approve")
    available.post("/api/requests/REQ-701/provision")
    assert available.post(URL).json() == {"detail": "INVALID_STATUS_TRANSITION"}


# ---- PII_DETECTED: body and query, zero writes, zero payload logging ----

@pytest.mark.parametrize("payload", [
    {"reason": f"owner {PII_EMAIL}"},
    {"reason": "call +1 415-555-0134"},
    {"note": "badge EMP-1234"},
    {"email": "x"},
    {"nested": {"items": ["ok", "9876543210"]}},
])
def test_pii_in_body_rejected_without_writes(available, payload):
    before = db.list_audit()
    r = available.post(URL, json=payload)
    assert r.status_code == 400 and r.json() == {"detail": "PII_DETECTED"}
    assert status_of(available) == "Available"
    assert db.list_audit() == before


@pytest.mark.parametrize("query", [
    {"reason": PII_EMAIL},
    {"email": "x"},
    {"note": "USR-42"},
    [("reason", "fine"), ("reason", "9876543210")],
], ids=["pii-value", "pii-key", "user-id", "repeated-key"])
def test_pii_in_query_rejected_without_writes(available, query):
    before = db.list_audit()
    r = available.post(URL, params=query)
    assert r.status_code == 400 and r.json() == {"detail": "PII_DETECTED"}
    assert status_of(available) == "Available"
    assert db.list_audit() == before


def test_non_pii_body_and_query_allowed(available):
    r = available.post(URL, params={"source": "ui"}, json={"reason": "End of life"})
    assert r.status_code == 200 and r.json()["status"] == "Retired"


def test_pii_payload_never_logged_or_returned(available, caplog):
    caplog.set_level(logging.DEBUG)
    r1 = available.post(URL, json={"reason": PII_EMAIL})
    r2 = available.post(URL, params={"reason": PII_EMAIL})
    for r in (r1, r2):
        assert PII_EMAIL not in r.text
    assert PII_EMAIL not in caplog.text
    assert not any(PII_EMAIL in json.dumps(e) for e in db.list_audit())


# ---- Atomicity ----

def test_retire_rolls_back_when_audit_write_fails(available, monkeypatch):
    def fail(*_a, **_k):
        raise sqlite3.OperationalError("simulated audit failure")

    with monkeypatch.context() as m:  # scoped, so the fixture's DB_PATH patch survives
        m.setattr(db, "write_audit", fail)
        with pytest.raises(sqlite3.OperationalError):
            db.retire_asset("AST-701")
    assert db.get_asset("AST-701")["status"] == "Available"
    assert retired_rows() == []


# ---- UI ----

def test_index_wires_retire_button_and_error_hints(client):
    html = client.get("/").text
    assert "/retire" in html and 'action: "retire"' in html
    assert 'a.status === "Available"' in html
    for code in ("INVALID_ASSET_ID", "COMPLIANCE_HOLD_ACTIVE", "INVALID_STATUS_TRANSITION",
                 "PII_DETECTED", "ASSET_NOT_FOUND"):
        assert code in html
    assert not contains_pii_text(html)
