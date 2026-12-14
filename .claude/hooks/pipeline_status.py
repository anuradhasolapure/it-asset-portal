import os
from datetime import datetime, timezone

STAGE_FILES = [
    "docs/sdlc/01-requirements.md",
    "docs/sdlc/02-architecture.md",
    "docs/sdlc/03-design-review.md",
    "docs/sdlc/04-impl-plan.md",
    "docs/sdlc/05-code-review.md",
    "docs/sdlc/06-verification-report.md",
    "docs/sdlc/07-pr-description.md",
]

def log_event(status: str, target: str, detail: str) -> None:
    os.makedirs("logs", exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open("logs/hook-audit.log", "a", encoding="utf-8") as f:
        f.write(f"[{ts}] [SessionStart] pipeline_status.py | Status: {status} | Target: '{target}' | Detail: {detail}\n")

def main() -> int:
    present = 0
    approved = 0
    for path in STAGE_FILES:
        if os.path.exists(path):
            present += 1
            if "status: Approved" in open(path, encoding="utf-8").read():
                approved += 1
    msg = f"SDLC artifacts present: {present}/{len(STAGE_FILES)}, approved: {approved}/{len(STAGE_FILES)}"
    log_event("SUCCESS", "docs/sdlc", msg)
    print(msg)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
