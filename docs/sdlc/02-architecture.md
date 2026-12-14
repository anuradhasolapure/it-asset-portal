---
stage: 2
story_id: IHD-13
version: 1
status: Approved
approved_by: Anuradha Solapure
approved_on: 2026-12-14
source: docs/sdlc/01-requirements.md
---
# Technical Architecture: IHD-13 (IT Asset Portal)

## Component Architecture
| Component | File | Responsibility |
| :--- | :--- | :--- |
| API & UI Router | `app.py` | FastAPI endpoints (`/api/assets`, `/api/requests`, `/api/audit`, `/healthz`, `/`) and error mapping |
| Persistence & Triggers | `db.py` | SQLite schema (`assets`, `asset_requests`, `audit_log`), atomic transactions, immutability triggers |
| PII Guardrail | `pii_guard.py` | Recursive key and regex inspection rejecting PII with `PII_DETECTED` |
| Web UI | `templates/index.html` | Operator portal with Compliance Hold banner, client-side PII pre-check, and Audit/Doc-Sync feed |
| Mock Data Seeder | `scripts/seed_mock_data.py` | Deterministic zero-PII dataset generator for local dev and QA verification |

## Data Flow
1. Incoming JSON payloads pass `pii_guard.assert_no_pii()` and regex ID validation (`^AST-\d{3,}$`, `^REQ-\d{3,}$`).
2. State transitions execute inside a single SQLite transaction in `db.py`, checking `assets.compliance_hold` before committing `Approved` or `Provisioned`.
3. Every mutation inserts an immutable row into `audit_log`; `/provision` additionally emits `DOC_SYNC` referencing Confluence `655444`.

## Guardrail Enforcement
- SQLite `BEFORE UPDATE` and `BEFORE DELETE` triggers on `audit_log` enforce append-only immutability at the storage engine level.
- Deterministic `.claude/hooks/` scripts (`gate_check.py`, `validate_artifact.py`, `run_tests.py`) enforce SDLC gates and zero-PII rules during development.
