import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

BLOCKED_FILES = re.compile(r"(^|[\\/])(\.env.*|.*\.pem|.*\.key|secrets\..*|credentials\..*)$", re.I)
PII_PATTERNS = [
    re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),
    re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"),
]
ALLOWLIST_DOMAINS = {"example.com", "test.local", "epam.com"}

STAGE_PREREQS = {
    "docs/sdlc/02-architecture.md": "docs/sdlc/01-requirements.md",
    "docs/sdlc/03-design-review.md": "docs/sdlc/02-architecture.md",
    "docs/sdlc/04-impl-plan.md": "docs/sdlc/03-design-review.md",
    "docs/sdlc/05-code-review.md": "docs/sdlc/04-impl-plan.md",
    "docs/sdlc/06-verification-report.md": "docs/sdlc/05-code-review.md",
    "docs/sdlc/07-pr-description.md": "docs/sdlc/06-verification-report.md",
}

def log_event(status: str, target: str, detail: str) -> None:
    os.makedirs("logs", exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open("logs/hook-audit.log", "a", encoding="utf-8") as f:
        f.write(f"[{ts}] [PreToolUse] gate_check.py | Status: {status} | Target: '{target}' | Detail: {detail}\n")

def normalize_path(raw_path: str) -> str:
    """Return a repo-relative POSIX path so absolute Windows paths hit the same rules.

    Paths outside the repo (or unresolvable) fall back to the slash-normalized input.
    """
    if not raw_path:
        return ""
    fallback = raw_path.replace("\\", "/")
    if fallback.startswith("./"):
        fallback = fallback[2:]
    path = Path(raw_path)
    if not path.is_absolute():
        return fallback
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except (ValueError, OSError):
        return fallback

def is_approved(path: str) -> bool:
    return os.path.exists(path) and "status: Approved" in open(path, encoding="utf-8").read()

def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    tool_input = payload.get("tool_input", {})
    raw_path = str(tool_input.get("file_path", ""))
    norm = normalize_path(raw_path)

    if BLOCKED_FILES.search(raw_path):
        log_event("BLOCK", norm, "Protected secret/env path denied")
        sys.stderr.write(f"Gate violation: protected file '{norm}' cannot be modified.\n")
        return 2

    if norm in STAGE_PREREQS:
        req = STAGE_PREREQS[norm]
        if not is_approved(req):
            log_event("BLOCK", norm, f"Prerequisite '{req}' is not Approved")
            sys.stderr.write(f"SDLC Gate violation: '{req}' must have 'status: Approved' before writing '{norm}'.\n")
            return 2

    if norm and not norm.startswith("tests/") and not norm.endswith("pii_guard.py"):
        content = str(tool_input.get("content", "")) + "\n" + str(tool_input.get("new_string", ""))
        for pat in PII_PATTERNS:
            for m in pat.findall(content):
                if "@" in m and any(d in m for d in ALLOWLIST_DOMAINS):
                    continue
                log_event("BLOCK", norm, "SOP-Asset-01 PII pattern detected")
                sys.stderr.write(f"SOP-Asset-01 violation: PII-like value blocked in '{norm}'.\n")
                return 2

    if norm:
        log_event("ALLOW", norm, "Preconditions and secret/PII scan passed")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
