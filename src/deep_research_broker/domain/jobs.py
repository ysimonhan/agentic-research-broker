"""Domain models for broker job state."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class JobStatus(StrEnum):
    """Allowed lifecycle states for a research job."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(slots=True)
class ResearchJob:
    """Persisted broker job."""

    id: str
    status: JobStatus
    prompt: str
    preset: str
    model: str | None
    max_steps: int | None
    result: dict[str, Any] | None
    error: str | None
    created_at: str
    updated_at: str


def utc_now_iso() -> str:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(UTC).isoformat()

