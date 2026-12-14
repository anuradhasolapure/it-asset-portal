# 6-Gate Peer Code Review Checklist
- [ ] Gate 1 — SOP-Asset-01 PII Guard parity (`pii_guard.py` + `templates/index.html`).
- [ ] Gate 2 — Opaque ID validation (`400 INVALID_ASSET_ID_FORMAT` / `INVALID_REQUEST_ID_FORMAT`).
- [ ] Gate 3 — Atomic state transitions & `409 COMPLIANCE_HOLD_ACTIVE`.
- [ ] Gate 4 — Immutable `audit_log` triggers & `DOC_SYNC 655444` emission.
- [ ] Gate 5 — Isolated `tmp_path` pytest coverage passing (`pytest -q --tb=short`).
- [ ] Gate 6 — Clean Git hygiene (no `.db`, `.env`, or `.claude/settings.local.json`).
