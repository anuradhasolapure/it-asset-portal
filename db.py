"""SQLite persistence for the IT Asset Portal. Stores attribute-only, non-PII data."""
import json
import os
import sqlite3
from datetime import datetime, timezone

DB_PATH = os.environ.get("IT_ASSET_PORTAL_DB", "it_asset_portal.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS assets (
    asset_id TEXT PRIMARY KEY,
    asset_type TEXT,
    model TEXT,
    status TEXT,
    compliance_hold TEXT DEFAULT 'None',
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT,
    action TEXT,
    entity_type TEXT,
    entity_id TEXT,
    details TEXT
);
CREATE TABLE IF NOT EXISTS asset_requests (
    request_id TEXT PRIMARY KEY,
    asset_id TEXT NOT NULL,
    status TEXT NOT NULL,
    justification TEXT,
    created_at TEXT,
    updated_at TEXT,
    FOREIGN KEY(asset_id) REFERENCES assets(asset_id)
);
CREATE TRIGGER IF NOT EXISTS audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is immutable'); END;
CREATE TRIGGER IF NOT EXISTS audit_log_no_delete
BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is immutable'); END;
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)
    conn.close()


def write_audit(conn: sqlite3.Connection, action: str, entity_type: str,
                entity_id: str, details: dict) -> None:
    """Append a non-PII audit entry. Callers pass only opaque IDs and field values."""
    conn.execute(
        "INSERT INTO audit_log (timestamp, action, entity_type, entity_id, details) "
        "VALUES (?, ?, ?, ?, ?)",
        (now(), action, entity_type, entity_id, json.dumps(details, sort_keys=True)),
    )


def list_assets() -> list[dict]:
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM assets ORDER BY asset_id").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_asset(asset_id: str) -> dict | None:
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_asset(asset: dict) -> dict | None:
    """Insert an asset; returns None if the asset_id already exists."""
    ts = now()
    record = {**asset, "created_at": ts, "updated_at": ts}
    conn = get_conn()
    try:
        with conn:
            conn.execute(
                "INSERT INTO assets (asset_id, asset_type, model, status, compliance_hold, "
                "created_at, updated_at) VALUES (:asset_id, :asset_type, :model, :status, "
                ":compliance_hold, :created_at, :updated_at)",
                record,
            )
            write_audit(conn, "ASSET_CREATED", "asset", asset["asset_id"],
                        {k: v for k, v in asset.items() if k != "asset_id"})
        return record
    except sqlite3.IntegrityError:
        return None
    finally:
        conn.close()


def update_asset(asset_id: str, changes: dict) -> dict | None:
    """Apply status/compliance_hold changes; returns None if the asset is missing."""
    conn = get_conn()
    try:
        with conn:
            row = conn.execute("SELECT * FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
            if row is None:
                return None
            before = dict(row)
            diff = {k: {"from": before[k], "to": v} for k, v in changes.items() if before[k] != v}
            if diff:
                sets = ", ".join(f"{k} = :{k}" for k in changes)
                conn.execute(
                    f"UPDATE assets SET {sets}, updated_at = :updated_at WHERE asset_id = :asset_id",
                    {**changes, "updated_at": now(), "asset_id": asset_id},
                )
                write_audit(conn, "ASSET_UPDATED", "asset", asset_id, diff)
            row = conn.execute("SELECT * FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
            return dict(row)
    finally:
        conn.close()


def list_audit() -> list[dict]:
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ---- Asset requests (Slice 2: IHD-15, IHD-16) ----

CONFLUENCE_PAGE_ID = "655444"


class RequestError(Exception):
    """Domain error carrying an HTTP status and a stable error code."""

    def __init__(self, status_code: int, code: str):
        super().__init__(code)
        self.status_code = status_code
        self.code = code


def list_requests() -> list[dict]:
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM asset_requests ORDER BY request_id").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_request(request_id: str) -> dict | None:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM asset_requests WHERE request_id = ?", (request_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_request(request_id: str, asset_id: str, justification: str | None) -> dict:
    ts = now()
    record = {"request_id": request_id, "asset_id": asset_id, "status": "Submitted",
              "justification": justification, "created_at": ts, "updated_at": ts}
    conn = get_conn()
    try:
        with conn:
            if conn.execute("SELECT 1 FROM assets WHERE asset_id = ?", (asset_id,)).fetchone() is None:
                raise RequestError(404, "ASSET_NOT_FOUND")
            if conn.execute("SELECT 1 FROM asset_requests WHERE request_id = ?",
                            (request_id,)).fetchone():
                raise RequestError(409, "REQUEST_ALREADY_EXISTS")
            conn.execute(
                "INSERT INTO asset_requests (request_id, asset_id, status, justification, "
                "created_at, updated_at) VALUES (:request_id, :asset_id, :status, "
                ":justification, :created_at, :updated_at)",
                record,
            )
            write_audit(conn, "REQUEST_SUBMITTED", "request", request_id,
                        {"asset_id": asset_id, "status": "Submitted"})
        return record
    finally:
        conn.close()


def transition_request(request_id: str, from_status: str, to_status: str,
                       check_hold: bool = False, reason: str | None = None) -> dict:
    """Atomically move a request between statuses, enforcing lifecycle and compliance hold."""
    conn = get_conn()
    try:
        with conn:
            req = conn.execute(
                "SELECT * FROM asset_requests WHERE request_id = ?", (request_id,)
            ).fetchone()
            if req is None:
                raise RequestError(404, "REQUEST_NOT_FOUND")
            if req["status"] != from_status:
                raise RequestError(409, "INVALID_STATUS_TRANSITION")
            asset_id = req["asset_id"]
            if check_hold:
                hold = conn.execute(
                    "SELECT compliance_hold FROM assets WHERE asset_id = ?", (asset_id,)
                ).fetchone()
                if hold is not None and hold["compliance_hold"] == "Active":
                    raise RequestError(409, "COMPLIANCE_HOLD_ACTIVE")

            ts = now()
            conn.execute(
                "UPDATE asset_requests SET status = ?, updated_at = ? WHERE request_id = ?",
                (to_status, ts, request_id),
            )
            details = {"asset_id": asset_id, "from": from_status, "to": to_status}
            if reason:
                details["reason"] = reason
            write_audit(conn, f"REQUEST_{to_status.upper()}", "request", request_id, details)

            if to_status == "Provisioned":
                conn.execute(
                    "UPDATE assets SET status = 'Provisioned', updated_at = ? WHERE asset_id = ?",
                    (ts, asset_id),
                )
                write_audit(conn, "ASSET_PROVISIONED", "asset", asset_id,
                            {"request_id": request_id, "status": "Provisioned"})
                write_audit(conn, "DOC_SYNC", "doc_sync", request_id,
                            {"confluence_page_id": CONFLUENCE_PAGE_ID, "request_id": request_id,
                             "asset_id": asset_id, "event": "PROVISIONED"})

            row = conn.execute(
                "SELECT * FROM asset_requests WHERE request_id = ?", (request_id,)
            ).fetchone()
            return dict(row)
    finally:
        conn.close()


# ---- Asset retirement (IHD-17) ----

def retire_asset(asset_id: str) -> dict:
    """Atomically move an asset Available -> Retired and append a zero-PII audit row.

    The UPDATE is guarded on the expected state, so a concurrent change between the
    read and the write cannot slip through; the audit insert shares the transaction.
    """
    conn = get_conn()
    try:
        with conn:
            row = conn.execute("SELECT * FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
            if row is None:
                raise RequestError(404, "ASSET_NOT_FOUND")
            if row["compliance_hold"] == "Active":
                raise RequestError(409, "COMPLIANCE_HOLD_ACTIVE")
            if row["status"] != "Available":
                raise RequestError(409, "INVALID_STATUS_TRANSITION")
            cur = conn.execute(
                "UPDATE assets SET status = 'Retired', updated_at = ? "
                "WHERE asset_id = ? AND status = 'Available' AND compliance_hold != 'Active'",
                (now(), asset_id),
            )
            if cur.rowcount != 1:
                raise RequestError(409, "INVALID_STATUS_TRANSITION")
            write_audit(conn, "ASSET_RETIRED", "asset", asset_id,
                        {"from": "Available", "to": "Retired"})
            row = conn.execute("SELECT * FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
            return dict(row)
    finally:
        conn.close()


def recent_audit(limit: int = 100) -> list[dict]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
