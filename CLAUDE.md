# CLAUDE.md — IT Asset & Ticket Portal

## Stack & Scope
- FastAPI (`app.py`) + SQLite (`it_asset_portal.db`) + Jinja2/HTML/JS UI + pytest.
- Implements `PLAN.md`: Jira Epic IHD-13 / Stories IHD-14..16; Confluence Page 655444.
- Deps live in `requirements.txt`; add `jinja2` and `httpx` (TestClient) when needed.

## Identifiers
- Opaque IDs only: `asset_id` matches `^AST-\d{3,}$`, `request_id` matches `^REQ-\d{3,}$`.
- Never key records on names, emails, employee/user IDs (`EMP-*`, `USR-*`).

## SOP-Asset-01 Guardrails
- Zero PII stored, logged, or returned (DB rows, logs, responses, audit entries).
- PII in a request payload -> HTTP 400 `{"detail": "PII_DETECTED"}`.
- Malformed `asset_id` -> HTTP 400. The code depends on the endpoint (don't unify without updating tests):
  - `POST /api/assets/{asset_id}/retire` (IHD-17) -> `{"detail": "INVALID_ASSET_ID"}`, checked before any DB access.
  - Legacy endpoints (`POST/GET/PATCH /api/assets...`, `POST /api/requests`) -> `{"detail": "INVALID_ASSET_ID_FORMAT"}`.
- Keep the existing `PII_PATTERN` middleware; align its error code to `PII_DETECTED`.

## Lifecycle & Compliance Hold
- Allowed: `Submitted -> Approved -> Provisioned`, or `Submitted -> Rejected`.
- Any other transition -> HTTP 409 `INVALID_STATUS_TRANSITION`.
- If `compliance_hold == "Active"`, approve/provision -> HTTP 409 `COMPLIANCE_HOLD_ACTIVE`.

## Audit & Doc Sync
- Every mutation writes an append-only `audit_log` row (no UPDATE/DELETE on it).
- Enforced by SQLite triggers `audit_log_no_update` / `audit_log_no_delete` in `db.py`, which
  `RAISE(ABORT, 'audit_log is immutable')` (lowercase message; there is no `AUDIT_LOG_IMMUTABLE` code).
- On Provisioned, emit a non-PII doc-sync audit event with `confluence_page_id: "655444"`.

## Testing
- Run: `pytest -q --tb=short`.
- Cover each error code above plus happy-path lifecycle and audit entries.

## Token & Output Efficiency
- Read CLAUDE.md and PLAN.md once per session; don't re-read unless changed.
- Never scan `.venv/`, `__pycache__/`, or `*.db` files.
- Never print full file contents after edits; report a 3-line summary of
  changed files/endpoints only.

## 8-Stage Agentic SDLC Control Plane (5-Dev Team)
- **CodeMie Bridge:** All 8 SDLC assistants live in AI/Run CodeMie and sync to `.claude/agents/*.md` via `codemie setup assistants`.
- **Settings & Hooks:** `.claude/settings.json` + `.github/hooks/hooks.json` (`pipeline_status.py`, `gate_check.py`, `validate_artifact.py`, `run_tests.py` -> `logs/hook-audit.log`). User overrides: copy `.claude/settings.local.example.json` to `~/.claude/settings.json`.
- **Commands, Rules & Skills:** `/stage-1-requirements` .. `/stage-8-pr` backed by `.claude/skills/`, `.claude/rules/`, and personal skill `~/.claude/skills/my-dev-workflow/SKILL.md`.
