# Changelog

## [v0.3.0] - 2026-12-14
### Added
- 8-stage Agentic SDLC control plane bridging AI/Run CodeMie assistants into `.claude/agents/` and `.claude/commands/`.
- Deterministic `SessionStart`, `PreToolUse`, and `PostToolUse` hooks logging to `logs/hook-audit.log`.
- Path-scoped team rules (`.claude/rules/`), template-backed skills (`.claude/skills/`), user-level settings/skill templates, and `scripts/seed_mock_data.py`.
- Human-approved SDLC stage documentation (`docs/sdlc/01-requirements.md` through `07-pr-description.md`).

## [v0.2.0] - 2026-12-14
### Added
- IT Asset Portal (`app.py`, `db.py`, `pii_guard.py`, `templates/index.html`) implementing Jira Epic `IHD-13` (`IHD-14..16`) and Confluence `655444` with 66 pytest checks.
