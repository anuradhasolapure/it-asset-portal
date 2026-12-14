import json
import re
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI(title="IT Asset & Ticket Portal - Starter v0.1")

# Barebones v0.1 seed: attribute-only asset records (no personal names, emails, or user IDs)
ASSETS = [
    {
        "asset_id": "AST-001",
        "role": "Software Engineer",
        "device": "MacBook Pro 16",
        "serial": "SN-44102",
        "os": "macOS",
        "installed_software": ["IntelliJ IDEA", "Postman", "Git"],
        "compliance_hold": "None",
    },
    {
        "asset_id": "AST-002",
        "role": "QA Analyst",
        "device": "MacBook Air M2",
        "serial": "SN-33019",
        "os": "macOS",
        "installed_software": ["Slack", "Chrome"],
        "compliance_hold": "Overdue hardware return (Monitor SN-1104)",
    },
]

PII_PATTERN = re.compile(
    r"([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+|\b(?:EMP|USR)-\d+\b)",
    re.IGNORECASE,
)


@app.middleware("http")
async def pii_guardrail(request: Request, call_next):
    body = await request.body()
    if body and PII_PATTERN.search(body.decode("utf-8", errors="ignore")):
        return JSONResponse(
            status_code=400,
            content={"detail": "[SECURITY-BLOCK] Payloads must not contain emails or employee/user IDs."},
        )
    return await call_next(request)


@app.get("/api/assets")
def get_assets():
    raw = json.dumps(ASSETS)
    return json.loads(PII_PATTERN.sub("[REDACTED]", raw))
