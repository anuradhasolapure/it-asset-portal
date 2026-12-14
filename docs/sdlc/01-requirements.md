---
stage: 1
story_id: IHD-13
version: 1
status: Approved
approved_by: Anuradha Solapure
approved_on: 2026-12-14
source: docs/inputs/IHD-13-epic.md
---
# Requirements Specification: IHD-13 (IT Asset Portal)

## Summary
Deliver a FastAPI + SQLite + Jinja2 IT Asset Portal enforcing SOP-Asset-01 zero-PII, opaque identifier, compliance-hold gating, and immutable audit/doc-sync guardrails across Jira stories `IHD-14`, `IHD-15`, and `IHD-16`.

## Functional Requirements
- **FR-001 (`IHD-14`):** Register and list hardware assets with opaque `asset_id` matching `^AST-\d{3,}$` and `compliance_hold` (`None` | `Active`).
- **FR-002 (`IHD-14`):** Reject any payload containing email, phone, SSN/PAN/Aadhaar patterns or PII keys with HTTP `400 PII_DETECTED`.
- **FR-003 (`IHD-15`):** Submit asset requests (`^REQ-\d{3,}$`) and enforce atomic transitions `Submitted -> Approved -> Provisioned` or `Submitted -> Rejected`.
- **FR-004 (`IHD-15`):** Block `/approve` and `/provision` with HTTP `409 COMPLIANCE_HOLD_ACTIVE` whenever the target asset has `compliance_hold == "Active"`.
- **FR-005 (`IHD-16`):** Record all mutations in an append-only SQLite `audit_log` and emit a non-PII `DOC_SYNC` entry referencing Confluence `655444` on `/provision`.

## Acceptance Criteria
- **AC-001:** Invalid `asset_id` / `request_id` returns HTTP `400`; PII payload returns HTTP `400 PII_DETECTED` with zero DB mutation.
- **AC-002:** Approving or provisioning a request on an `Active` compliance-hold asset returns HTTP `409 COMPLIANCE_HOLD_ACTIVE`.
- **AC-003:** `UPDATE` or `DELETE` on `audit_log` raises a SQLite trigger abort; `/provision` appends `DOC_SYNC` (`confluence_page_id=655444`).
