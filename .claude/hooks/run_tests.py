import json
import os
import subprocess
import sys
from datetime import datetime, timezone

def log_event(status: str, target: str, detail: str) -> None:
    os.makedirs("logs", exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open("logs/hook-audit.log", "a", encoding="utf-8") as f:
        f.write(f"[{ts}] [PostToolUse] run_tests.py | Status: {status} | Target: '{target}' | Detail: {detail}\n")

def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    norm = str(payload.get("tool_input", {}).get("file_path", "")).replace("\\", "/")
    if not norm.endswith((".py", ".html")) or norm.startswith(".claude/"):
        return 0
    res = subprocess.run([sys.executable, "-m", "pytest", "-q", "-k", "not browser", "--tb=short"], capture_output=True, text=True)
    if res.returncode != 0:
        log_event("FAIL", norm, "Fast pytest regression check failed")
        sys.stderr.write("PostToolUse pytest failed:\n" + res.stdout + "\n" + res.stderr)
        return 2
    summary = res.stdout.strip().splitlines()[-1] if res.stdout.strip() else "passed"
    log_event("PASS", norm, summary)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
