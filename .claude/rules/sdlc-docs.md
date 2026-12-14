---
paths: ["docs/sdlc/*.md"]
---
# SDLC Governance & Front-Matter Rules
- Every artifact in `docs/sdlc/` must begin with YAML front matter (`stage`, `story_id`, `version`, `status`, `approved_by`, `approved_on`, `source`).
- Agents write `status: Draft` or `status: In Review` only; `status: Approved` is reserved strictly for human sign-off.
