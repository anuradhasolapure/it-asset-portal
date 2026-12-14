# Design Review Checklist
- [ ] Every FR and AC in `01-requirements.md` maps to a concrete component.
- [ ] Opaque ID regexes (`^AST-\d{3,}$`, `^REQ-\d{3,}$`) enforced at entry points.
- [ ] Zero PII stored in SQLite tables, audit logs, or UI forms.
- [ ] `compliance_hold == "Active"` blocks `/approve` and `/provision` with HTTP `409`.
