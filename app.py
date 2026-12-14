import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Body, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field

import db
from pii_guard import PII_ERROR_CODE, body_contains_pii, contains_pii

ASSET_ID_RE = re.compile(r"^AST-\d{3,}$")
REQUEST_ID_RE = re.compile(r"^REQ-\d{3,}$")
APP_VERSION = "0.2.0"
CONFLUENCE_PAGE_ID = db.CONFLUENCE_PAGE_ID
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="IT Asset & Ticket Portal", version=APP_VERSION, lifespan=lifespan)


class AssetCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset_id: str
    asset_type: str = Field(min_length=1, max_length=64)
    model: str = Field(min_length=1, max_length=128)
    status: str = Field(default="Available", min_length=1, max_length=32)
    compliance_hold: Literal["None", "Active"] = "None"


class AssetUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str | None = Field(default=None, min_length=1, max_length=32)
    compliance_hold: Literal["None", "Active"] | None = None


class RequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str
    asset_id: str
    justification: str | None = Field(default=None, max_length=500)


class RejectBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=500)


def validate_asset_id(asset_id: str) -> None:
    if not ASSET_ID_RE.match(asset_id):
        raise HTTPException(status_code=400, detail="INVALID_ASSET_ID_FORMAT")


def validate_request_id(request_id: str) -> None:
    if not REQUEST_ID_RE.match(request_id):
        raise HTTPException(status_code=400, detail="INVALID_REQUEST_ID_FORMAT")


@app.middleware("http")
async def pii_guardrail(request: Request, call_next):
    """SOP-Asset-01: reject any payload carrying PII before it reaches handlers."""
    if request.method in {"POST", "PUT", "PATCH"} and body_contains_pii(await request.body()):
        return JSONResponse(status_code=400, content={"detail": PII_ERROR_CODE})
    return await call_next(request)


@app.exception_handler(db.RequestError)
async def request_error_handler(_request: Request, exc: db.RequestError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.code})


@app.get("/healthz")
def healthz():
    return {"status": "ok", "version": APP_VERSION}


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(
        request, "index.html",
        {"version": APP_VERSION, "confluence_page_id": CONFLUENCE_PAGE_ID},
    )


@app.get("/api/assets")
def get_assets():
    return db.list_assets()


@app.get("/api/assets/{asset_id}")
def get_asset(asset_id: str):
    validate_asset_id(asset_id)
    asset = db.get_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="ASSET_NOT_FOUND")
    return asset


@app.post("/api/assets", status_code=201)
def create_asset(payload: AssetCreate):
    validate_asset_id(payload.asset_id)
    created = db.create_asset(payload.model_dump())
    if created is None:
        raise HTTPException(status_code=409, detail="ASSET_ALREADY_EXISTS")
    return created


@app.patch("/api/assets/{asset_id}")
def update_asset(asset_id: str, payload: AssetUpdate):
    validate_asset_id(asset_id)
    changes = payload.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(status_code=400, detail="NO_FIELDS_TO_UPDATE")
    updated = db.update_asset(asset_id, changes)
    if updated is None:
        raise HTTPException(status_code=404, detail="ASSET_NOT_FOUND")
    return updated


@app.post("/api/assets/{asset_id}/retire")
def retire_asset(asset_id: str, request: Request, payload: dict = Body(default={})):
    """IHD-17: retire an Available asset. ID is validated before any DB access."""
    if not ASSET_ID_RE.match(asset_id):
        raise HTTPException(status_code=400, detail="INVALID_ASSET_ID")
    # The middleware already rejects PII bodies; re-check here (defence in depth) and also
    # scan query parameters. Payload values are never logged or persisted.
    query = [{k: v} for k, v in request.query_params.multi_items()]  # keeps repeated keys
    if (payload and contains_pii(payload)) or (query and contains_pii(query)):
        raise HTTPException(status_code=400, detail=PII_ERROR_CODE)
    return db.retire_asset(asset_id)


@app.post("/api/requests", status_code=201)
def create_request(payload: RequestCreate):
    validate_request_id(payload.request_id)
    validate_asset_id(payload.asset_id)
    return db.create_request(payload.request_id, payload.asset_id, payload.justification)


@app.get("/api/requests")
def get_requests():
    return db.list_requests()


@app.get("/api/requests/{request_id}")
def get_request(request_id: str):
    validate_request_id(request_id)
    req = db.get_request(request_id)
    if req is None:
        raise HTTPException(status_code=404, detail="REQUEST_NOT_FOUND")
    return req


@app.post("/api/requests/{request_id}/approve")
def approve_request(request_id: str):
    validate_request_id(request_id)
    return db.transition_request(request_id, "Submitted", "Approved", check_hold=True)


@app.post("/api/requests/{request_id}/reject")
def reject_request(request_id: str, payload: RejectBody | None = Body(default=None)):
    validate_request_id(request_id)
    reason = payload.reason if payload else None
    return db.transition_request(request_id, "Submitted", "Rejected", reason=reason)


@app.post("/api/requests/{request_id}/provision")
def provision_request(request_id: str):
    validate_request_id(request_id)
    return db.transition_request(request_id, "Approved", "Provisioned", check_hold=True)


@app.get("/api/audit")
def get_audit(limit: int = Query(default=100, ge=1, le=1000)):
    return db.recent_audit(limit)
