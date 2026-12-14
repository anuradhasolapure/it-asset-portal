---
paths: ["tests/*.py"]
---
# Verification & Test Isolation Rules
- Every test must use an isolated temporary SQLite database (`tmp_path`) and never mutate `it_asset_portal.db`.
- Map new tests explicitly to Jira stories (`IHD-14`, `IHD-15`, `IHD-16`) and SOP-Asset-01 error codes.
