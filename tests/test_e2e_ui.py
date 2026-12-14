import json
import socket
import sys
import threading
import time
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db  # noqa: E402
from app import app  # noqa: E402
from pii_guard import PII_KEYS, contains_pii_text  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    with TestClient(app) as c:
        yield c


class FormFieldParser(HTMLParser):
    """Collects form controls and every element id from the rendered page."""

    def __init__(self):
        super().__init__()
        self.fields: list[dict] = []
        self.ids: set[str] = set()
        self.testids: set[str] = set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        if "data-testid" in a:
            self.testids.add(a["data-testid"])
        if tag in {"input", "select", "textarea"}:
            self.fields.append({"tag": tag, **a})


def parse(html: str) -> FormFieldParser:
    p = FormFieldParser()
    p.feed(html)
    return p


# ---- Health & page rendering ----

def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "version": "0.2.0"}


def test_index_renders_with_expected_controls(client):
    r = client.get("/")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    page = parse(r.text)
    assert {"compliance-hold-banner", "asset-registry", "request-workflow", "audit-feed",
            "assets-table", "requests-table", "audit-list", "message"} <= page.testids | page.ids
    assert {"asset-form", "asset-id", "asset-type", "asset-model", "asset-hold", "asset-submit",
            "request-form", "request-id", "request-asset-id", "request-justification",
            "request-submit", "audit-refresh"} <= page.ids
    for path in ("/api/requests/", "/approve", "/reject", "/provision", "/api/audit"):
        assert path in r.text
    assert "655444" in r.text
    assert 'pattern="AST-\\d{3,}"' in r.text and 'pattern="REQ-\\d{3,}"' in r.text
    hold = next(f for f in page.fields if f.get("id") == "asset-hold")
    assert hold["tag"] == "select"


def test_index_has_zero_pii_inputs(client):
    html = client.get("/").text
    page = parse(html)
    assert page.fields, "expected form controls"
    for f in page.fields:
        for attr in ("name", "id", "data-field"):
            value = (f.get(attr) or "").lower().replace("-", "_")
            assert value not in PII_KEYS, f"PII-like control {attr}={value}"
        assert f.get("type", "text") not in {"email", "tel"}
        assert f.get("autocomplete", "") not in {"email", "name", "tel", "street-address"}
    data_fields = {f["data-field"] for f in page.fields if "data-field" in f}
    assert data_fields == {"asset_id", "asset_type", "model", "compliance_hold",
                           "request_id", "justification"}
    assert not contains_pii_text(html)


def test_index_includes_client_side_pii_guard(client):
    html = client.get("/").text
    assert "PII_PATTERNS" in html and "hasPII" in html
    for code in ("PII_DETECTED", "COMPLIANCE_HOLD_ACTIVE", "INVALID_STATUS_TRANSITION"):
        assert code in html


# ---- End-to-end API flow driven the same way the UI does ----

def test_end_to_end_flow(client):
    assert client.get("/").status_code == 200

    r = client.post("/api/assets", json={"asset_id": "AST-301", "asset_type": "Laptop",
                                         "model": "ThinkPad X1", "compliance_hold": "Active"})
    assert r.status_code == 201

    r = client.post("/api/requests", json={"request_id": "REQ-301", "asset_id": "AST-301",
                                           "justification": "Role-based refresh"})
    assert r.status_code == 201 and r.json()["status"] == "Submitted"

    r = client.post("/api/requests", json={"request_id": "REQ-302", "asset_id": "AST-301",
                                           "justification": "ping 415-555-0134"})
    assert r.status_code == 400 and r.json()["detail"] == "PII_DETECTED"

    r = client.post("/api/requests/REQ-301/approve")
    assert r.status_code == 409 and r.json()["detail"] == "COMPLIANCE_HOLD_ACTIVE"

    r = client.patch("/api/assets/AST-301", json={"compliance_hold": "None"})
    assert r.status_code == 200 and r.json()["compliance_hold"] == "None"

    r = client.post("/api/requests/REQ-301/provision")
    assert r.status_code == 409 and r.json()["detail"] == "INVALID_STATUS_TRANSITION"

    assert client.post("/api/requests/REQ-301/approve").json()["status"] == "Approved"
    assert client.post("/api/requests/REQ-301/provision").json()["status"] == "Provisioned"
    assert client.get("/api/assets/AST-301").json()["status"] == "Provisioned"

    audit = client.get("/api/audit").json()
    doc_sync = [e for e in audit if e["action"] == "DOC_SYNC"]
    assert len(doc_sync) == 1
    details = json.loads(doc_sync[0]["details"])
    assert details["confluence_page_id"] == "655444"
    assert details["request_id"] == "REQ-301"
    assert not any(contains_pii_text(json.dumps(e)) for e in audit)


# ---- Optional real-browser check (skips if Playwright's Chromium is not installed) ----

def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def live_server(tmp_path, monkeypatch):
    uvicorn = pytest.importorskip("uvicorn")
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "ui.db"))
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
def page():
    sync_api = pytest.importorskip("playwright.sync_api")
    pw = sync_api.sync_playwright().start()
    try:
        browser = pw.chromium.launch()
    except Exception as exc:  # browser binaries missing
        pw.stop()
        pytest.skip(f"Playwright Chromium unavailable: {type(exc).__name__}")
    pg = browser.new_page()
    yield pg
    browser.close()
    pw.stop()


def test_browser_ui_flow(live_server, page):
    page.goto(live_server)
    page.fill("#asset-id", "AST-401")
    page.fill("#asset-type", "Laptop")
    page.fill("#asset-model", "ThinkPad X1")
    page.select_option("#asset-hold", "Active")
    page.click("#asset-submit")
    page.wait_for_selector('tr[data-asset-id="AST-401"]')
    assert page.is_visible("#compliance-hold-banner")

    page.fill("#request-id", "REQ-401")
    page.fill("#request-asset-id", "AST-401")
    page.fill("#request-justification", "mail a.b@example.com")
    page.click("#request-submit")
    assert "PII_DETECTED" in page.text_content("#message")

    page.fill("#request-justification", "Role-based refresh")
    page.click("#request-submit")
    row = 'tr[data-request-id="REQ-401"]'
    page.wait_for_selector(row)

    page.click(f'{row} button[data-action="approve"]')
    page.wait_for_function(
        "document.querySelector('#message').textContent.includes('COMPLIANCE_HOLD_ACTIVE')")

    page.click('tr[data-asset-id="AST-401"] button[data-action="toggle-hold"]')
    page.wait_for_function("document.querySelector('#compliance-hold-banner').hidden")

    page.click(f'{row} button[data-action="approve"]')
    page.wait_for_selector(f'{row} button[data-action="provision"]:not([disabled])')
    page.click(f'{row} button[data-action="provision"]')
    page.wait_for_selector('#audit-list li[data-action="DOC_SYNC"]')
    assert "655444" in page.text_content('#audit-list li[data-action="DOC_SYNC"]')
