import argparse
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import db  # noqa: E402
from pii_guard import assert_no_pii  # noqa: E402

SAMPLE_ASSETS = [
    {"asset_id": "AST-101", "asset_type": "Laptop", "model": "MacBook Pro 14 M3", "compliance_hold": "None"},
    {"asset_id": "AST-102", "asset_type": "Laptop", "model": "ThinkPad X1 Carbon Gen 12", "compliance_hold": "None"},
    {"asset_id": "AST-103", "asset_type": "Monitor", "model": "Dell UltraSharp U2723QE", "compliance_hold": "None"},
    {"asset_id": "AST-104", "asset_type": "Dock", "model": "CalDigit TS4 Thunderbolt", "compliance_hold": "None"},
    {"asset_id": "AST-105", "asset_type": "Laptop", "model": "MacBook Air 15 (Audit Hold)", "compliance_hold": "Active"},
]

def seed(db_path: str, reset: bool = False) -> None:
    os.environ["IT_ASSET_DB_PATH"] = db_path
    if hasattr(db, "DB_PATH"):
        db.DB_PATH = db_path
    if reset and os.path.exists(db_path):
        os.remove(db_path)

    db.init_db()
    conn = sqlite3.connect(db_path)
    try:
        for item in SAMPLE_ASSETS:
            assert_no_pii(item)
            if not conn.execute("SELECT 1 FROM assets WHERE asset_id = ?", (item["asset_id"],)).fetchone():
                conn.execute(
                    """INSERT INTO assets (asset_id, asset_type, model, status, compliance_hold, created_at, updated_at)
                       VALUES (?, ?, ?, 'Available', ?, datetime('now'), datetime('now'))""",
                    (item["asset_id"], item["asset_type"], item["model"], item["compliance_hold"]),
                )
                conn.execute(
                    """INSERT INTO audit_log (timestamp, action, entity_type, entity_id, details)
                       VALUES (datetime('now'), 'ASSET_REGISTERED', 'asset', ?, ?)""",
                    (item["asset_id"], f"Seeded {item['asset_type']} ({item['model']}) hold={item['compliance_hold']}"),
                )

        for req_id, asset_id, status, justification in [
            ("REQ-101", "AST-101", "Submitted", "Engineering workstation onboarding allocation"),
            ("REQ-102", "AST-102", "Approved", "QA automation test rig allocation"),
            ("REQ-103", "AST-103", "Rejected", "Duplicate peripheral request"),
            ("REQ-104", "AST-104", "Provisioned", "Docking station rollout batch 1"),
        ]:
            assert_no_pii({"request_id": req_id, "asset_id": asset_id, "justification": justification})
            if not conn.execute("SELECT 1 FROM asset_requests WHERE request_id = ?", (req_id,)).fetchone():
                conn.execute(
                    """INSERT INTO asset_requests (request_id, asset_id, status, justification, created_at, updated_at)
                       VALUES (?, ?, ?, ?, datetime('now'), datetime('now'))""",
                    (req_id, asset_id, status, justification),
                )
                conn.execute(
                    """INSERT INTO audit_log (timestamp, action, entity_type, entity_id, details)
                       VALUES (datetime('now'), ?, 'request', ?, ?)""",
                    (f"REQUEST_{status.upper()}", req_id, f"Seeded request for {asset_id} -> {status}"),
                )
                if status == "Provisioned":
                    conn.execute("UPDATE assets SET status = 'Provisioned', updated_at = datetime('now') WHERE asset_id = ?", (asset_id,))
                    conn.execute(
                        """INSERT INTO audit_log (timestamp, action, entity_type, entity_id, details)
                           VALUES (datetime('now'), 'DOC_SYNC', 'request', ?, 'confluence_page_id=655444 synced')""",
                        (req_id,),
                    )
        conn.commit()
    finally:
        conn.close()
    print(f"Seeded {db_path}: 5 assets (AST-101..105, AST-105 on Active hold) and 4 requests (REQ-101..104).")

if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Seed zero-PII mock data for IT Asset Portal.")
    p.add_argument("--db", default="it_asset_portal.db")
    p.add_argument("--reset", action="store_true")
    a = p.parse_args()
    seed(a.db, reset=a.reset)
