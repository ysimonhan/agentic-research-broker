from typing import Any

import pytest

from deep_research_broker.services.provider import build_agent_payload
from deep_research_broker.services.worker import run_pending_once
from deep_research_broker.storage.sqlite import JobStore


class FakeProvider:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def run(
        self,
        *,
        prompt: str,
        preset: str,
        model: str | None = None,
        max_steps: int | None = None,
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "prompt": prompt,
                "preset": preset,
                "model": model,
                "max_steps": max_steps,
            }
        )
        return {
            "response_id": "resp_test",
            "model": model or "default-model",
            "final_answer": "Synthetic answer.",
            "citations": [],
            "usage": {"total_tokens": 12},
        }


def test_build_agent_payload_uses_provider_shape() -> None:
    payload = build_agent_payload(
        prompt="Analyze the synthetic market.",
        preset="deep-research",
        model="research-model",
        max_steps=5,
    )

    assert payload == {
        "input": "Analyze the synthetic market.",
        "preset": "deep-research",
        "model": "research-model",
        "max_steps": 5,
    }


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_worker_completes_pending_job(tmp_path) -> None:
    store = JobStore(tmp_path / "jobs.db")
    await store.init()
    try:
        job_id = await store.create_job(
            prompt="Analyze the synthetic market.",
            preset="deep-research",
            model="research-model",
        )
        provider = FakeProvider()

        attempted = await run_pending_once(store, provider)
        job = await store.get_job(job_id)
    finally:
        await store.close()

    assert attempted == 1
    assert provider.calls[0]["prompt"] == "Analyze the synthetic market."
    assert job is not None
    assert job.status.value == "completed"
    assert job.result is not None
    assert job.result["final_answer"] == "Synthetic answer."
