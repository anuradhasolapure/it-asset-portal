---
paths: ["*.py", "templates/*.html", "scripts/*.py"]
---
# SOP-Asset-01 Compliance Rules
- Never store, log, or render PII (names, emails, phone numbers, SSN/PAN/Aadhaar).
- Keep client-side regex checks in `templates/index.html` synchronized with `pii_guard.py`.
- Ensure `/provision` emits a non-PII `DOC_SYNC` audit entry referencing `confluence_page_id=655444`.
