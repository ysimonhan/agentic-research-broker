"""FastAPI broker for long-running research jobs."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import Depends, FastAPI, Header, HTTPException, Request

from deep_research_broker.api.schemas import JobCreated, JobResponse, ResearchRequest
from deep_research_broker.config import Settings
from deep_research_broker.domain.jobs import ResearchJob
from deep_research_broker.storage.sqlite import JobStore


def get_settings() -> Settings:
    """Return environment-backed application settings."""
    return Settings()


def verify_token(
    authorization: str = Header(default=""),
    settings: Settings = Depends(get_settings),
) -> None:
    """Validate bearer-token auth for protected broker endpoints."""
    if not settings.broker_api_key:
        raise HTTPException(status_code=500, detail="BROKER_API_KEY is not configured")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or token != settings.broker_api_key:
        raise HTTPException(status_code=401, detail="Invalid or missing bearer token")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize shared broker state for the app lifespan."""
    settings = get_settings()
    store = JobStore(settings.database_path)
    await store.init()
    app.state.settings = settings
    app.state.store = store
    try:
        yield
    finally:
        await store.close()


app = FastAPI(title="deep-research-broker", lifespan=lifespan)


def _store(request: Request) -> JobStore:
    return request.app.state.store


@app.get("/health")
async def health() -> dict[str, str]:
    """Return broker process health."""
    return {"status": "ok"}


@app.post("/research", response_model=JobCreated, dependencies=[Depends(verify_token)])
async def start_research(req: ResearchRequest, request: Request) -> JobCreated:
    """Create a pending research job and return its ID."""
    job_id = await _store(request).create_job(
        prompt=req.prompt,
        preset=req.preset,
        model=req.model,
        max_steps=req.max_steps,
    )
    return JobCreated(job_id=job_id)


@app.get("/research/{job_id}", response_model=JobResponse, dependencies=[Depends(verify_token)])
async def get_research(job_id: str, request: Request) -> JobResponse:
    """Return the current state for a research job."""
    job = await _store(request).get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    return _job_response(job)


def _job_response(job: ResearchJob) -> JobResponse:
    return JobResponse(
        job_id=job.id,
        status=job.status.value,
        prompt=job.prompt,
        preset=job.preset,
        model=job.model,
        max_steps=job.max_steps,
        created_at=job.created_at,
        updated_at=job.updated_at,
        error=job.error,
        result=job.result,
    )

