import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import db  # noqa: E402
from pii_guard import body_contains_pii  # noqa: E402

SAMPLE_ASSETS = [
    {"asset_id": "AST-101", "asset_type": "Laptop", "model": "MacBook Pro 14 M3", "status": "Available", "compliance_hold": "None"},
    {"asset_id": "AST-102", "asset_type": "Laptop", "model": "ThinkPad X1 Carbon Gen 12", "status": "Available", "compliance_hold": "None"},
    {"asset_id": "AST-103", "asset_type": "Monitor", "model": "Dell UltraSharp U2723QE", "status": "Available", "compliance_hold": "None"},
    {"asset_id": "AST-104", "asset_type": "Dock", "model": "CalDigit TS4 Thunderbolt", "status": "Available", "compliance_hold": "None"},
    {"asset_id": "AST-105", "asset_type": "Laptop", "model": "MacBook Air 15 (Audit Hold)", "status": "Available", "compliance_hold": "Active"},
]

SAMPLE_REQUESTS = [
    ("REQ-101", "AST-101", "Submitted", "Engineering workstation onboarding allocation"),
    ("REQ-102", "AST-102", "Approved", "QA automation test rig allocation"),
    ("REQ-103", "AST-103", "Rejected", "Duplicate peripheral request"),
    ("REQ-104", "AST-104", "Provisioned", "Docking station rollout batch 1"),
]


def guard_no_pii(payload: dict) -> None:
    raw_bytes = json.dumps(payload).encode("utf-8")
    if body_contains_pii(raw_bytes):
        raise ValueError(f"SOP-Asset-01 PII_DETECTED in seed payload: {payload}")


def seed(db_path: str, reset: bool = False) -> None:
    os.environ["IT_ASSET_DB_PATH"] = db_path
    db.DB_PATH = db_path
    if reset and os.path.exists(db_path):
        os.remove(db_path)

    db.init_db()
    for item in SAMPLE_ASSETS:
        guard_no_pii(item)
        if db.get_asset(item["asset_id"]) is None:
            db.create_asset(item)

    for req_id, asset_id, target_status, justification in SAMPLE_REQUESTS:
        guard_no_pii({"request_id": req_id, "asset_id": asset_id, "justification": justification})
        if db.get_request(req_id) is None:
            db.create_request(req_id, asset_id, justification)
            if target_status == "Approved":
                db.transition_request(req_id, "Submitted", "Approved", check_hold=True)
            elif target_status == "Rejected":
                db.transition_request(req_id, "Submitted", "Rejected", reason="Duplicate peripheral request")
            elif target_status == "Provisioned":
                db.transition_request(req_id, "Submitted", "Approved", check_hold=True)
                db.transition_request(req_id, "Approved", "Provisioned", check_hold=True)

    print(f"Seeded {db_path}: 5 assets (AST-101..105, AST-105 on Active hold) and 4 requests (REQ-101..104).")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Seed zero-PII mock data for IT Asset Portal.")
    p.add_argument("--db", default="it_asset_portal.db")
    p.add_argument("--reset", action="store_true")
    a = p.parse_args()
    seed(a.db, reset=a.reset)