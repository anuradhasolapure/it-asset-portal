---
paths: ["app.py", "db.py", "pii_guard.py"]
---
# Backend & Persistence Rules
- Use parameterized SQL queries (`?`) and atomic transactions in `db.py`.
- Enforce opaque IDs (`^AST-\d{3,}$`, `^REQ-\d{3,}$`) and structured machine error codes (`PII_DETECTED`, `COMPLIANCE_HOLD_ACTIVE`, `INVALID_STATUS_TRANSITION`).
