"""API request and response schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ResearchRequest(BaseModel):
    """Request to submit a new research job."""

    prompt: str = Field(min_length=10, max_length=20_000)
    preset: str = Field(default="deep-research", min_length=3, max_length=80)
    model: str | None = Field(default=None, max_length=120)
    max_steps: int | None = Field(default=None, ge=1, le=100)


class JobCreated(BaseModel):
    """Response returned after a job is accepted."""

    job_id: str
    status: str = "pending"
    message: str = "Research job submitted. Poll GET /research/{job_id} for results."


class JobResponse(BaseModel):
    """Current state of a research job."""

    job_id: str
    status: str
    prompt: str
    preset: str
    created_at: str
    updated_at: str
    model: str | None = None
    max_steps: int | None = None
    error: str | None = None
    result: dict[str, Any] | None = None

