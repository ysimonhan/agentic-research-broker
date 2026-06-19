"""Domain profiles for shared Perplexity Agent API eval runs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class EvalProfile:
    """Domain-specific configuration for one search eval family."""

    key: str
    dataset_name: str
    cases_path: Path
    models_path: Path
    reports_dir: Path
    tools: list[dict[str, Any]]
    evaluator_set: str
    dataset_description: str
    experiment_name_prefix: str
    experiment_description: str
    metadata_feature: str


EVAL_PROFILES: dict[str, EvalProfile] = {
    "people-search": EvalProfile(
        key="people-search",
        dataset_name="plex-people-search-v1",
        cases_path=Path("evals/perplexity/datasets/people_ds_seed.jsonl"),
        models_path=Path("evals/perplexity/configs/people_search_models.json"),
        reports_dir=Path("evals/perplexity/reports/people-search"),
        tools=[
            {"type": "fetch_url"},
            {"type": "people_search"},
            {
                "type": "web_search",
                "max_tokens": 4000,
                "max_tokens_per_page": 1000,
            },
        ],
        evaluator_set="people_search",
        dataset_description="Perplexity Agent API people-search eval cases.",
        experiment_name_prefix="plex-people-search",
        experiment_description="Compare Perplexity Agent API models for people-search workflows.",
        metadata_feature="people-search",
    ),
    "finance-search": EvalProfile(
        key="finance-search",
        dataset_name="plex-finance-search-v1",
        cases_path=Path("evals/perplexity/datasets/finance_ds_seed.jsonl"),
        models_path=Path("evals/perplexity/configs/finance_search_models.json"),
        reports_dir=Path("evals/perplexity/reports/finance-search"),
        tools=[
            {"type": "fetch_url"},
            {"type": "finance_search"},
            {
                "type": "web_search",
                "max_tokens": 3000, # lower than people search since more number's based than people data
                "max_tokens_per_page": 1000,
            },
        ],
        evaluator_set="finance_search",
        dataset_description="Perplexity Agent API finance-search eval cases.",
        experiment_name_prefix="plex-finance-search",
        experiment_description="Compare Perplexity Agent API models for finance-search workflows.",
        metadata_feature="finance-search",
    ),
}


def resolve_profile(eval_name: str) -> EvalProfile:
    """Return the configured eval profile or raise a CLI-friendly error."""
    try:
        return EVAL_PROFILES[eval_name]
    except KeyError as exc:
        available = ", ".join(sorted(EVAL_PROFILES))
        raise ValueError(f"Unknown eval {eval_name!r}. Available evals: {available}") from exc
