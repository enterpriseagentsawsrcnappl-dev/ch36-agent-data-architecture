"""HTTP API for the agent data architecture. Swagger UI at /docs, OpenAPI at /openapi.json.

The caller's role comes from the X-Role header set by the gateway, never from the body.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import mcp_server
from app.agent import LineageAssistant
from app.config import Settings, get_settings
from app.seed import seed
from app.store import Store, build_store
from app.tools import (approve_source, authorize, freshness, list_sources, read_context, run_pipeline,
                       search_catalogue, trace_lineage)

app = FastAPI(
    title="Data Architecture for an Agent Platform (ch36)",
    version="0.1.0",
    description="Ingests three synthetic source systems into raw, curated and context zones, records lineage "
                "from source to context record, hides restricted columns by role, and answers lineage questions "
                "from the catalogue. PRD: PRD-CH36-AGENT-DATA-ARCHITECTURE.",
)


class ErrorOut(BaseModel):
    code: str
    message: str


class SourceOut(BaseModel):
    id: str
    name: str
    steward: str | None
    approved: bool


class RunOut(BaseModel):
    ingested: int
    skipped: list[str]
    ran_at: str


class ContextOut(BaseModel):
    id: str
    source_id: str
    subject_id: str
    fields: dict[str, Any] = Field(description="Restricted fields are '[restricted]' unless the role has PII clearance.")
    ingested_at: str


class LineageOut(BaseModel):
    id: str
    context_id: str
    source_id: str
    path: list[str]
    catalogue_ids: list[str]


class CatalogueOut(BaseModel):
    id: str
    field: str
    source_id: str
    description: str
    steward: str


class FreshnessOut(BaseModel):
    source_id: str
    last_ingested_at: str | None
    fresh: bool


class QuestionIn(BaseModel):
    question: str = Field(min_length=3, max_length=300, examples=["Where does policy premium come from?"])


class AnswerOut(BaseModel):
    answer: str
    citations: list[str]
    path: list[str]
    handoff: bool
    trace: list[str]


_state: dict[str, Any] = {}


def get_store() -> Store:
    return _state["store"]


def get_role(request: Request) -> str:
    role = request.headers.get("X-Role")
    if not role:
        raise HTTPException(status_code=401, detail={"code": "unauthenticated", "message": "X-Role header is required"})
    return role


def require(action: str):
    def check(role: str = Depends(get_role)) -> str:
        try:
            authorize(role, action)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail={"code": "forbidden", "message": str(exc)}) from exc
        return role
    return check


@app.on_event("startup")
def startup() -> None:
    settings: Settings = get_settings()
    store = build_store(settings.database_url)
    seed(store)
    _state["store"] = store
    mcp_server.bind(store)


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content=detail)


@app.get("/health/live", tags=["health"], summary="Liveness probe")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"], summary="Readiness probe")
def ready() -> dict[str, Any]:
    s = get_settings()
    return {"status": "ok", "store": "postgres" if s.database_url else "memory", "publish_to_aws": s.publish_to_aws}


@app.get("/v1/sources", response_model=list[SourceOut], tags=["sources"], summary="List source systems and approval state",
         responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def sources(role: str = Depends(require("read_sources"))) -> list[SourceOut]:
    return [SourceOut(**s) for s in list_sources(get_store())]


@app.post("/v1/sources/{source_id}/approve", response_model=SourceOut, tags=["sources"],
          summary="Steward approves a source for ingestion",
          responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}, 404: {"model": ErrorOut}})
def approve(source_id: str, role: str = Depends(require("approve_source"))) -> SourceOut:
    source = approve_source(get_store(), role, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "source not found"})
    return SourceOut(**source)


@app.post("/v1/pipeline/runs", response_model=RunOut, status_code=201, tags=["pipeline"],
          summary="Run the ingestion pipeline over approved sources",
          responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def run(role: str = Depends(require("run_pipeline"))) -> RunOut:
    store = get_store()
    result = run_pipeline(store, role, datetime.now(timezone.utc))
    settings = get_settings()
    if settings.publish_to_aws:  # optional: mirror the zones to S3 and DynamoDB (not used in tests)
        from app.aws import AwsPublisher
        publisher = AwsPublisher(settings)
        for record in store.list("raw"):
            publisher.publish_raw(record["id"], record)
        for record in store.list("context"):
            publisher.publish_context(record)
    return RunOut(**result)


@app.get("/v1/freshness", response_model=list[FreshnessOut], tags=["pipeline"],
         summary="Freshness of each approved source against the configured limit",
         responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def check_freshness(role: str = Depends(require("read_sources"))) -> list[FreshnessOut]:
    hours = get_settings().freshness_hours
    return [FreshnessOut(**f) for f in freshness(get_store(), role, datetime.now(timezone.utc), hours)]


@app.get("/v1/context-records", response_model=list[ContextOut], tags=["context"],
         summary="Read agent context records (restricted columns hidden by role)",
         responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def context(subject_id: str | None = Query(default=None, max_length=40),
            role: str = Depends(require("read_context"))) -> list[ContextOut]:
    return [ContextOut(**r) for r in read_context(get_store(), role, subject_id)]


@app.get("/v1/context-records/{context_id}/lineage", response_model=LineageOut, tags=["lineage"],
         summary="Lineage path from source to a context record",
         responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}, 404: {"model": ErrorOut}})
def lineage(context_id: str, role: str = Depends(require("lineage"))) -> LineageOut:
    record = trace_lineage(get_store(), role, context_id)
    if record is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "no lineage for that record"})
    return LineageOut(**record)


@app.get("/v1/catalogue", response_model=list[CatalogueOut], tags=["catalogue"],
         summary="Search the data catalogue", responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def catalogue(q: str = Query(default="", max_length=100), role: str = Depends(require("catalogue"))) -> list[CatalogueOut]:
    return [CatalogueOut(**e) for e in search_catalogue(get_store(), role, q)]


@app.post("/v1/lineage/questions", response_model=AnswerOut, tags=["lineage"],
          summary="Ask the lineage assistant where a field comes from",
          responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def ask(body: QuestionIn, role: str = Depends(require("lineage"))) -> AnswerOut:
    result = LineageAssistant(get_store()).answer(role, body.question)
    return AnswerOut(answer=result.answer, citations=result.citations, path=result.path,
                     handoff=result.handoff, trace=result.trace)
