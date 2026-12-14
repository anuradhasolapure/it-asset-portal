# Jira Epic IHD-13 — IT Asset Portal v0.2 (SOP-Asset-01)
- **Epic:** `IHD-13` | **Confluence Technical Design:** Page `655444`
- **IHD-14:** Asset Registry CRUD with opaque `^AST-\d{3,}$` IDs and HTTP `400 PII_DETECTED` guardrails.
- **IHD-15:** Atomic Request Lifecycle (`Submitted -> Approved -> Provisioned` / `Rejected`) with HTTP `409 COMPLIANCE_HOLD_ACTIVE` gating when `compliance_hold == "Active"`.
- **IHD-16:** Immutable SQLite `audit_log` (via `BEFORE UPDATE`/`BEFORE DELETE` triggers), non-PII `DOC_SYNC` referencing Confluence `655444`, Web UI (`templates/index.html`), and `GET /healthz`.
