"""FastAPI broker for long-running research jobs."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator
import asyncio
import logging

from fastapi import Depends, FastAPI, Header, HTTPException, Request

from deep_research_broker.api.schemas import JobCreated, JobResponse, ResearchRequest
from deep_research_broker.config import Settings
from deep_research_broker.domain.jobs import ResearchJob
from deep_research_broker.services.provider import PerplexityResearchProvider
from deep_research_broker.services.worker import run_worker_loop
from deep_research_broker.storage.sqlite import JobStore

log = logging.getLogger(__name__)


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
    app.state.worker_task = None
    app.state.worker = "disabled"
    if settings.worker_enabled and settings.perplexity_api_key:
        provider = PerplexityResearchProvider(settings)
        worker_task = asyncio.create_task(run_worker_loop(store, provider), name="research-worker")
        app.state.worker_task = worker_task
        app.state.worker = "running"
    elif settings.worker_enabled:
        app.state.worker = "disabled_missing_provider_key"
        log.warning("Worker disabled because PERPLEXITY_API_KEY is not configured")
    try:
        yield
    finally:
        worker_task = app.state.worker_task
        if worker_task is not None:
            worker_task.cancel()
            try:
                await worker_task
            except asyncio.CancelledError:
                pass
        await store.close()


app = FastAPI(title="deep-research-broker", lifespan=lifespan)


def _store(request: Request) -> JobStore:
    return request.app.state.store


@app.get("/health")
async def health(request: Request) -> dict[str, str]:
    """Return broker process health."""
    return {"status": "ok", "worker": request.app.state.worker}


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
