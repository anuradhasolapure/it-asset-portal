import json
import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db  # noqa: E402
from app import app  # noqa: E402
from pii_guard import contains_pii_text  # noqa: E402

VALID = {"asset_id": "AST-101", "asset_type": "Laptop", "model": "MacBook Pro 16"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    with TestClient(app) as c:
        yield c


def test_create_get_list_asset(client):
    r = client.post("/api/assets", json=VALID)
    assert r.status_code == 201
    body = r.json()
    assert body["asset_id"] == "AST-101"
    assert body["compliance_hold"] == "None"
    assert body["status"] == "Available"

    assert client.get("/api/assets/AST-101").json()["model"] == "MacBook Pro 16"
    assert [a["asset_id"] for a in client.get("/api/assets").json()] == ["AST-101"]


def test_duplicate_and_missing_asset(client):
    client.post("/api/assets", json=VALID)
    assert client.post("/api/assets", json=VALID).status_code == 409
    r = client.get("/api/assets/AST-999")
    assert r.status_code == 404 and r.json()["detail"] == "ASSET_NOT_FOUND"


@pytest.mark.parametrize("bad_id", ["AST-1", "AST-01", "ast-001", "XYZ-001", "AST-00A", "AST-001-X"])
def test_invalid_asset_id_on_create(client, bad_id):
    r = client.post("/api/assets", json={**VALID, "asset_id": bad_id})
    assert r.status_code == 400
    assert r.json()["detail"] == "INVALID_ASSET_ID_FORMAT"


def test_invalid_asset_id_on_get_and_patch(client):
    assert client.get("/api/assets/BAD-1").json()["detail"] == "INVALID_ASSET_ID_FORMAT"
    r = client.patch("/api/assets/BAD-1", json={"status": "Assigned"})
    assert r.status_code == 400 and r.json()["detail"] == "INVALID_ASSET_ID_FORMAT"


@pytest.mark.parametrize("payload", [
    {**VALID, "model": "owner jane.doe@example.com"},
    {**VALID, "model": "call +1 415-555-0134"},
    {**VALID, "model": "9876543210"},
    {**VALID, "model": "SSN 123-45-6789"},
    {**VALID, "model": "PAN ABCDE1234F"},
    {**VALID, "model": "Aadhaar 1234 5678 9012"},
    {**VALID, "model": "assigned EMP-4521"},
    {**VALID, "name": "Jane Doe"},
    {**VALID, "Email": "x"},
    {**VALID, "user_email": "x"},
    {**VALID, "employee_name": "x"},
    {**VALID, "phone": "x"},
    {**VALID, "address": "x"},
])
def test_pii_rejected_on_create(client, payload):
    r = client.post("/api/assets", json=payload)
    assert r.status_code == 400
    assert r.json()["detail"] == "PII_DETECTED"
    assert client.get("/api/assets").json() == []
    assert db.list_audit() == []


def test_pii_rejected_on_patch(client):
    client.post("/api/assets", json=VALID)
    r = client.patch("/api/assets/AST-101", json={"status": "Assigned to bob@corp.com"})
    assert r.status_code == 400 and r.json()["detail"] == "PII_DETECTED"
    assert client.get("/api/assets/AST-101").json()["status"] == "Available"


@pytest.mark.parametrize("text", ["MacBook Pro 16", "AST-001", "SN-44102", "Dell Latitude 7440"])
def test_non_pii_values_allowed(text):
    assert not contains_pii_text(text)


def test_compliance_hold_toggle(client):
    client.post("/api/assets", json=VALID)
    r = client.patch("/api/assets/AST-101", json={"compliance_hold": "Active"})
    assert r.status_code == 200 and r.json()["compliance_hold"] == "Active"
    r = client.patch("/api/assets/AST-101", json={"compliance_hold": "None"})
    assert r.status_code == 200 and r.json()["compliance_hold"] == "None"


def test_invalid_compliance_hold_rejected(client):
    r = client.post("/api/assets", json={**VALID, "compliance_hold": "Overdue"})
    assert r.status_code == 422
    client.post("/api/assets", json=VALID)
    assert client.patch("/api/assets/AST-101", json={"compliance_hold": "Maybe"}).status_code == 422


def test_patch_status_and_missing(client):
    client.post("/api/assets", json=VALID)
    r = client.patch("/api/assets/AST-101", json={"status": "Assigned"})
    assert r.status_code == 200 and r.json()["status"] == "Assigned"
    assert client.patch("/api/assets/AST-404", json={"status": "Assigned"}).status_code == 404
    assert client.patch("/api/assets/AST-101", json={}).status_code == 400


def test_audit_log_entries_are_non_pii(client):
    client.post("/api/assets", json=VALID)
    client.patch("/api/assets/AST-101", json={"status": "Assigned", "compliance_hold": "Active"})

    entries = db.list_audit()
    assert [e["action"] for e in entries] == ["ASSET_CREATED", "ASSET_UPDATED"]
    assert all(e["entity_type"] == "asset" and e["entity_id"] == "AST-101" for e in entries)
    update = json.loads(entries[1]["details"])
    assert update == {"status": {"from": "Available", "to": "Assigned"},
                      "compliance_hold": {"from": "None", "to": "Active"}}
    for e in entries:
        assert not contains_pii_text(json.dumps(e))


def test_audit_log_is_immutable(client):
    client.post("/api/assets", json=VALID)
    conn = db.get_conn()
    try:
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("UPDATE audit_log SET action = 'X'")
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("DELETE FROM audit_log")
    finally:
        conn.close()
