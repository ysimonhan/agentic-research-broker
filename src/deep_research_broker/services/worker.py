"""Background worker for executing pending research jobs."""

from __future__ import annotations

import asyncio
import logging

from deep_research_broker.services.provider import ResearchProvider
from deep_research_broker.storage.sqlite import JobStore

log = logging.getLogger(__name__)


async def run_pending_once(store: JobStore, provider: ResearchProvider) -> int:
    """Run all currently pending jobs once and return the number attempted."""
    jobs = await store.get_pending_jobs()
    for job in jobs:
        try:
            await store.set_running(job.id)
            result = await provider.run(
                prompt=job.prompt,
                preset=job.preset,
                model=job.model,
                max_steps=job.max_steps,
            )
            await store.set_completed(job.id, result)
        except Exception as exc:
            log.exception("Research job failed: %s", job.id)
            await store.set_failed(job.id, f"{type(exc).__name__}: {exc}")
    return len(jobs)


async def run_worker_loop(
    store: JobStore,
    provider: ResearchProvider,
    *,
    poll_interval_seconds: float = 5.0,
) -> None:
    """Run the worker forever until cancelled."""
    while True:
        await run_pending_once(store, provider)
        await asyncio.sleep(poll_interval_seconds)

