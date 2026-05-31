"""Research provider adapters."""

from __future__ import annotations

from typing import Any, Protocol

import httpx

from deep_research_broker.config import Settings
from deep_research_broker.domain.normalize import normalize_response


class ResearchProvider(Protocol):
    """Interface implemented by live and fake research providers."""

    async def run(
        self,
        *,
        prompt: str,
        preset: str,
        model: str | None = None,
        max_steps: int | None = None,
    ) -> dict[str, Any]:
        """Run a research request and return a normalized result dictionary."""


class PerplexityResearchProvider:
    """HTTP adapter for Perplexity's Agent API."""

    def __init__(self, settings: Settings, timeout_seconds: float = 1800.0) -> None:
        if not settings.perplexity_api_key:
            raise RuntimeError("PERPLEXITY_API_KEY is required for the live provider")
        self._base_url = settings.perplexity_base_url.rstrip("/")
        self._api_key = settings.perplexity_api_key
        self._timeout_seconds = timeout_seconds

    async def run(
        self,
        *,
        prompt: str,
        preset: str,
        model: str | None = None,
        max_steps: int | None = None,
    ) -> dict[str, Any]:
        """Run a provider request and return the normalized result."""
        payload = build_agent_payload(
            prompt=prompt,
            preset=preset,
            model=model,
            max_steps=max_steps,
        )
        async with httpx.AsyncClient(
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            timeout=self._timeout_seconds,
        ) as client:
            response = await client.post(f"{self._base_url}/v1/agent", json=payload)
            response.raise_for_status()
            raw = response.json()

        normalized = normalize_response(raw, prompt=prompt, preset=preset)
        return {
            "response_id": normalized.response_id,
            "model": normalized.model,
            "output_text": normalized.output_text,
            "final_answer": normalized.final_answer,
            "citations": [
                {
                    "index": citation.index,
                    "title": citation.title,
                    "url": citation.url,
                    "snippet": citation.snippet,
                }
                for citation in normalized.citations
            ],
            "reasoning_trace": normalized.reasoning_trace,
            "usage": normalized.usage,
        }


def build_agent_payload(
    *,
    prompt: str,
    preset: str,
    model: str | None = None,
    max_steps: int | None = None,
) -> dict[str, Any]:
    """Build the provider request payload from broker inputs."""
    payload: dict[str, Any] = {
        "input": prompt,
        "preset": preset,
    }
    if model:
        payload["model"] = model
    if max_steps is not None:
        payload["max_steps"] = max_steps
    return payload

