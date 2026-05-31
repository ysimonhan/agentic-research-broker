"""Domain models for normalized research results."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class Citation:
    """Source citation returned by a research provider."""

    index: int
    title: str
    url: str
    snippet: str = ""


@dataclass(slots=True)
class ResearchResult:
    """Provider-agnostic normalized research result."""

    preset: str
    prompt: str
    response_id: str
    model: str
    output_text: str
    final_answer: str
    citations: list[Citation] = field(default_factory=list)
    reasoning_trace: list[str] = field(default_factory=list)
    usage: dict[str, Any] = field(default_factory=dict)
    raw_response: dict[str, Any] = field(default_factory=dict)
    raw_path: Path | None = None


@dataclass(slots=True)
class ProbeResult:
    """Result of a CLI probe call including a markdown preview."""

    result: ResearchResult
    markdown_preview: str

