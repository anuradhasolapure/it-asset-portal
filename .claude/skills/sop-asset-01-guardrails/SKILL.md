---
name: sop-asset-01-guardrails
description: Enforce SOP-Asset-01 opaque IDs, zero PII, compliance hold gating, immutable audit_log, and DOC_SYNC 655444.
---
1. `asset_id` matches `^AST-\d{3,}$`; `request_id` matches `^REQ-\d{3,}$`.
2. Reject emails, phone numbers, SSN/PAN/Aadhaar, and PII keys with HTTP `400 PII_DETECTED`.
3. Enforce `Submitted -> Approved -> Provisioned` / `Submitted -> Rejected` and block `compliance_hold == "Active"` with HTTP `409 COMPLIANCE_HOLD_ACTIVE`.
4. Emit `DOC_SYNC` referencing `confluence_page_id=655444` on `/provision`.
