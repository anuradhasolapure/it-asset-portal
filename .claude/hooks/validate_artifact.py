import json
import os
import sys
from datetime import datetime, timezone

REQUIRED_HEADINGS = {
    "docs/sdlc/01-requirements.md": ["## Summary", "## Functional Requirements", "## Acceptance Criteria"],
    "docs/sdlc/02-architecture.md": ["## Component Architecture", "## Data Flow", "## Guardrail Enforcement"],
    "docs/sdlc/03-design-review.md": ["## Review Areas", "## Risk Findings", "## Verdict"],
    "docs/sdlc/04-impl-plan.md": ["## Execution Order", "## Task Breakdown"],
    "docs/sdlc/05-code-review.md": ["## Review Areas", "## Findings", "## Review Verdict"],
    "docs/sdlc/06-verification-report.md": ["## Test Summary", "## Traceability Matrix", "## Verdict"],
    "docs/sdlc/07-pr-description.md": ["## Summary", "## Changes Made", "## Verification"],
}

def log_event(status: str, target: str, detail: str) -> None:
    os.makedirs("logs", exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open("logs/hook-audit.log", "a", encoding="utf-8") as f:
        f.write(f"[{ts}] [PostToolUse] validate_artifact.py | Status: {status} | Target: '{target}' | Detail: {detail}\n")

def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    norm = str(payload.get("tool_input", {}).get("file_path", "")).replace("\\", "/")
    if norm.startswith("./"):
        norm = norm[2:]
    if norm not in REQUIRED_HEADINGS or not os.path.exists(norm):
        return 0

    text = open(norm, encoding="utf-8-sig").read()
    missing = [h for h in REQUIRED_HEADINGS[norm] if h not in text]
    if not text.startswith("---") or "stage:" not in text or "status:" not in text:
        missing.insert(0, "YAML front matter (stage/status)")
    if missing:
        detail = "Missing required sections: " + ", ".join(missing)
        log_event("INVALID", norm, detail)
        sys.stderr.write(f"Artifact schema error in '{norm}': {detail}\n")
        return 2
    log_event("VALID", norm, "Front matter and required SDLC headings verified")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

