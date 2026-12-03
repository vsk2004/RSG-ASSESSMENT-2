"""FastAPI application: HTTP routes only. All logic lives in the modules it calls.

Endpoints (full schema at /docs when the server runs):
  POST /api/audit                 -> run an audit and return the full JSON result (synchronous)
  POST /api/audits                -> start an audit in the background, returns {audit_id} (202)
  GET  /api/audits                -> audit history
  GET  /api/audits/{id}           -> status, live progress and (when done) the result
  POST /api/audits/{id}/projection-> projected score for a chosen set of fixes
  GET  /api/compare?a=ID&b=ID     -> compare two audits of the same website
  GET  /api/health                -> health + LLM configuration status
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import db
from .ai.llm_client import provider_status
from .audit_service import PROGRESS, AuditError, start_audit
from .compare import compare_results
from .config import settings
from .models import AuditRequest, AuditResult, ProjectionRequest
from .projection import project
from .url_validation import URLValidationError, validate_url

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

@asynccontextmanager
async def lifespan(_: FastAPI):
    db.mark_interrupted()  # audits running when the server stopped can never finish
    yield


app = FastAPI(lifespan=lifespan, title="AI Marketing Intelligence Assistant", version="1.0.0",
              description="Crawls a website, measures 5 SEO metrics, scores it deterministically "
                          "and uses an LLM only for explanations and fix proposals.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    errs = exc.errors()
    if any(e.get("loc", [None])[-1] == "url" and e.get("type") == "missing" for e in errs):
        return error(422, "missing_url", "The request body must include a 'url' field.")
    first = errs[0] if errs else {}
    field = ".".join(str(x) for x in first.get("loc", []) if x != "body")
    return error(422, "invalid_request", f"Invalid request: {field or 'body'} - {first.get('msg', 'invalid value')}")


@app.exception_handler(HTTPException)
async def http_handler(_: Request, exc: HTTPException):
    if isinstance(exc.detail, dict):
        return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})
    return error(exc.status_code, "error", str(exc.detail))


async def _start(req: AuditRequest, background: bool):
    try:
        url = validate_url(req.url)
    except URLValidationError as e:
        status = 422 if e.code == "missing_url" else 400
        raise HTTPException(status, {"code": e.code, "message": e.message})
    try:
        return await start_audit(url, req.max_pages, req.max_depth, req.use_ai, background)
    except AuditError as e:
        raise HTTPException(e.http_status, {"code": e.code, "message": e.message})


@app.post("/api/audit", response_model=AuditResult, summary="Run an audit and return the full result")
async def audit_sync(req: AuditRequest):
    _, result = await _start(req, background=False)
    return result


@app.post("/api/audits", status_code=202, summary="Start an audit in the background")
async def audit_async(req: AuditRequest):
    audit_id, _ = await _start(req, background=True)
    return {"audit_id": audit_id, "status_url": f"/api/audits/{audit_id}"}


@app.get("/api/audits", summary="Audit history")
def history(limit: int = 50):
    return {"audits": db.list_audits(limit)}


@app.get("/api/audits/{audit_id}", summary="Audit status, progress and result")
def get_audit(audit_id: str):
    row = db.get(audit_id)
    if not row:
        raise HTTPException(404, {"code": "not_found", "message": f"No audit with id '{audit_id}'."})
    return {"id": audit_id, "status": row["status"], "error": row["error"],
            "progress": PROGRESS.get(audit_id), "result": row["result"]}


@app.post("/api/audits/{audit_id}/projection", summary="Projected score for selected fixes (simulation)")
def projection(audit_id: str, req: ProjectionRequest):
    row = db.get(audit_id)
    if not row or not row["result"]:
        raise HTTPException(404, {"code": "not_found", "message": "Completed audit not found."})
    result = AuditResult.model_validate(row["result"])
    return project(result.metrics, result.issues, req.issue_ids).model_dump()


@app.get("/api/compare", summary="Compare two audits of the same website")
def compare(a: str, b: str):
    ra, rb = db.get(a), db.get(b)
    if not ra or not rb or not ra["result"] or not rb["result"]:
        raise HTTPException(404, {"code": "not_found", "message": "Both audits must exist and be completed."})
    if ra["domain"].removeprefix("www.") != rb["domain"].removeprefix("www."):
        raise HTTPException(400, {"code": "different_sites", "message": "Audits are of different websites."})
    return compare_results(ra["result"], rb["result"])


@app.get("/api/health")
def health():
    return {"status": "ok", "llm": provider_status(),
            "limits": {"max_pages": settings.max_pages, "max_depth": settings.max_depth,
                       "crawl_delay_s": settings.crawl_delay, "concurrency": settings.concurrency}}
