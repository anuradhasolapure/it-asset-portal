---
name: my-dev-workflow
description: Personal developer workflow skill for local Uvicorn startup, SQLite mock resets, and pre-push checks.
---
# My Local Dev Workflow (Personal User Skill)
1. Reset local database with deterministic non-PII records: `python scripts/seed_mock_data.py --reset`
2. Verify SDLC gates and audit log: `python .claude/hooks/pipeline_status.py`
3. Start local UI server: `uvicorn app:app --reload` -> `http://127.0.0.1:8000`
4. Run fast regression check before pushing: `pytest -q -k "not browser" --tb=short`
