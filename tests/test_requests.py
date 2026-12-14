import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db  # noqa: E402
from app import app  # noqa: E402
from pii_guard import contains_pii_text  # noqa: E402

ASSET = {"asset_id": "AST-201", "asset_type": "Laptop", "model": "Dell Latitude 7440"}
REQ = {"request_id": "REQ-001", "asset_id": "AST-201", "justification": "New hire laptop"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    with TestClient(app) as c:
        assert c.post("/api/assets", json=ASSET).status_code == 201
        yield c


@pytest.fixture
def submitted(client):
    assert client.post("/api/requests", json=REQ).status_code == 201
    return client


def set_hold(client, value):
    assert client.patch("/api/assets/AST-201", json={"compliance_hold": value}).status_code == 200


def actions(client):
    return [e["action"] for e in reversed(client.get("/api/audit").json())]


# ---- Creation & lookup ----

def test_create_request_submitted(client):
    r = client.post("/api/requests", json=REQ)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "Submitted" and body["asset_id"] == "AST-201"
    assert client.get("/api/requests/REQ-001").json()["status"] == "Submitted"
    assert [x["request_id"] for x in client.get("/api/requests").json()] == ["REQ-001"]
    assert actions(client)[-1] == "REQUEST_SUBMITTED"


@pytest.mark.parametrize("bad_id", ["REQ-1", "REQ-01", "req-001", "AST-001", "REQ-00X"])
def test_invalid_request_id(client, bad_id):
    r = client.post("/api/requests", json={**REQ, "request_id": bad_id})
    assert r.status_code == 400 and r.json()["detail"] == "INVALID_REQUEST_ID_FORMAT"


def test_invalid_request_id_on_path(client):
    for method, path in [("get", "/api/requests/BAD-1"), ("post", "/api/requests/BAD-1/approve"),
                         ("post", "/api/requests/BAD-1/reject"),
                         ("post", "/api/requests/BAD-1/provision")]:
        r = getattr(client, method)(path)
        assert r.status_code == 400 and r.json()["detail"] == "INVALID_REQUEST_ID_FORMAT"


def test_invalid_asset_id_on_request(client):
    r = client.post("/api/requests", json={**REQ, "asset_id": "AST-1"})
    assert r.status_code == 400 and r.json()["detail"] == "INVALID_ASSET_ID_FORMAT"


def test_missing_asset_and_request(client):
    r = client.post("/api/requests", json={**REQ, "asset_id": "AST-999"})
    assert r.status_code == 404 and r.json()["detail"] == "ASSET_NOT_FOUND"
    r = client.get("/api/requests/REQ-404")
    assert r.status_code == 404 and r.json()["detail"] == "REQUEST_NOT_FOUND"
    assert client.post("/api/requests/REQ-404/approve").status_code == 404


def test_duplicate_request(submitted):
    r = submitted.post("/api/requests", json=REQ)
    assert r.status_code == 409 and r.json()["detail"] == "REQUEST_ALREADY_EXISTS"


# ---- PII ----

@pytest.mark.parametrize("payload", [
    {**REQ, "justification": "for jane.doe@example.com"},
    {**REQ, "justification": "call 9876543210"},
    {**REQ, "justification": "SSN 123-45-6789"},
    {**REQ, "employee_name": "Jane Doe"},
    {**REQ, "user_email": "x"},
])
def test_pii_rejected_on_create(client, payload):
    r = client.post("/api/requests", json=payload)
    assert r.status_code == 400 and r.json()["detail"] == "PII_DETECTED"
    assert client.get("/api/requests").json() == []


def test_pii_rejected_on_reject_reason(submitted):
    r = submitted.post("/api/requests/REQ-001/reject", json={"reason": "ask bob@corp.com"})
    assert r.status_code == 400 and r.json()["detail"] == "PII_DETECTED"
    assert submitted.get("/api/requests/REQ-001").json()["status"] == "Submitted"


# ---- Lifecycle ----

def test_happy_path_submitted_approved_provisioned(submitted):
    r = submitted.post("/api/requests/REQ-001/approve")
    assert r.status_code == 200 and r.json()["status"] == "Approved"
    r = submitted.post("/api/requests/REQ-001/provision")
    assert r.status_code == 200 and r.json()["status"] == "Provisioned"
    assert submitted.get("/api/assets/AST-201").json()["status"] == "Provisioned"
    assert actions(submitted)[-5:] == ["REQUEST_SUBMITTED", "REQUEST_APPROVED",
                                      "REQUEST_PROVISIONED", "ASSET_PROVISIONED", "DOC_SYNC"]


def test_reject_with_reason(submitted):
    r = submitted.post("/api/requests/REQ-001/reject", json={"reason": "Budget not approved"})
    assert r.status_code == 200 and r.json()["status"] == "Rejected"
    entry = submitted.get("/api/audit").json()[0]
    assert entry["action"] == "REQUEST_REJECTED"
    assert json.loads(entry["details"])["reason"] == "Budget not approved"


def test_reject_without_body(submitted):
    r = submitted.post("/api/requests/REQ-001/reject")
    assert r.status_code == 200 and r.json()["status"] == "Rejected"


def assert_invalid(r):
    assert r.status_code == 409 and r.json()["detail"] == "INVALID_STATUS_TRANSITION"


def test_provision_from_submitted_is_invalid(submitted):
    assert_invalid(submitted.post("/api/requests/REQ-001/provision"))


def test_double_approve_and_reject_after_approve_invalid(submitted):
    submitted.post("/api/requests/REQ-001/approve")
    assert_invalid(submitted.post("/api/requests/REQ-001/approve"))
    assert_invalid(submitted.post("/api/requests/REQ-001/reject"))


def test_rejected_is_terminal(submitted):
    submitted.post("/api/requests/REQ-001/reject")
    for action in ("approve", "reject", "provision"):
        assert_invalid(submitted.post(f"/api/requests/REQ-001/{action}"))


def test_provisioned_is_terminal(submitted):
    submitted.post("/api/requests/REQ-001/approve")
    submitted.post("/api/requests/REQ-001/provision")
    for action in ("approve", "reject", "provision"):
        assert_invalid(submitted.post(f"/api/requests/REQ-001/{action}"))


# ---- Compliance hold ----

def assert_hold(r):
    assert r.status_code == 409 and r.json()["detail"] == "COMPLIANCE_HOLD_ACTIVE"


def test_compliance_hold_blocks_approve(submitted):
    set_hold(submitted, "Active")
    assert_hold(submitted.post("/api/requests/REQ-001/approve"))
    assert submitted.get("/api/requests/REQ-001").json()["status"] == "Submitted"
    set_hold(submitted, "None")
    assert submitted.post("/api/requests/REQ-001/approve").status_code == 200


def test_compliance_hold_blocks_provision(submitted):
    submitted.post("/api/requests/REQ-001/approve")
    set_hold(submitted, "Active")
    assert_hold(submitted.post("/api/requests/REQ-001/provision"))
    assert submitted.get("/api/requests/REQ-001").json()["status"] == "Approved"
    assert submitted.get("/api/assets/AST-201").json()["status"] != "Provisioned"
    assert "DOC_SYNC" not in actions(submitted)
    set_hold(submitted, "None")
    assert submitted.post("/api/requests/REQ-001/provision").status_code == 200


def test_compliance_hold_does_not_block_reject(submitted):
    set_hold(submitted, "Active")
    assert submitted.post("/api/requests/REQ-001/reject").status_code == 200


# ---- Audit & doc sync ----

def test_doc_sync_entry_references_confluence_page(submitted):
    submitted.post("/api/requests/REQ-001/approve")
    submitted.post("/api/requests/REQ-001/provision")
    doc_sync = [e for e in submitted.get("/api/audit").json() if e["action"] == "DOC_SYNC"]
    assert len(doc_sync) == 1
    details = json.loads(doc_sync[0]["details"])
    assert details["confluence_page_id"] == "655444"
    assert details["request_id"] == "REQ-001" and details["asset_id"] == "AST-201"


def test_audit_is_recent_first_limited_and_non_pii(submitted):
    submitted.post("/api/requests/REQ-001/approve")
    submitted.post("/api/requests/REQ-001/provision")
    entries = submitted.get("/api/audit").json()
    assert [e["id"] for e in entries] == sorted((e["id"] for e in entries), reverse=True)
    assert len(submitted.get("/api/audit?limit=2").json()) == 2
    assert submitted.get("/api/audit?limit=0").status_code == 422
    for e in entries:
        assert not contains_pii_text(json.dumps(e))
