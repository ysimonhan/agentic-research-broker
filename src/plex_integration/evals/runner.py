# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "langfuse",
#   "perplexityai",
#   "python-dotenv",
# ]
# ///

"""Run model comparison evals for Perplexity Agent API search tools."""

from __future__ import annotations

import argparse
import json
import logging
import os
import time
import uuid
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from plex_integration.evals.profiles import EVAL_PROFILES, EvalProfile, resolve_profile
from plex_integration.evals.scorers import get_item_evaluators, get_run_evaluators


LOGGER = logging.getLogger(__name__)


class LangfuseLike(Protocol):
    """Subset of Langfuse client methods used by the eval runner."""

    def create_dataset(self, **kwargs: Any) -> Any:
        """Create a Langfuse dataset."""

    def create_dataset_item(self, **kwargs: Any) -> Any:
        """Create a Langfuse dataset item."""

    def get_dataset(self, name: str) -> Any:
        """Fetch a Langfuse dataset."""

    def run_experiment(self, **kwargs: Any) -> Any:
        """Run a Langfuse experiment."""

    def flush(self) -> None:
        """Flush pending Langfuse events."""


@dataclass(frozen=True)
class EvalCase:
    """A single search evaluation case."""

    id: str
    input: str
    instructions: str
    language_preference: str
    expected_output: dict[str, Any]
    metadata: dict[str, Any]


@dataclass(frozen=True)
class ModelConfig:
    """Perplexity Agent API model configuration for one eval run."""

    id: str
    label: str
    reasoning_effort: str
    max_steps: int
    max_output_tokens: int


@dataclass(frozen=True)
class AgentResult:
    """Structured task output returned to Langfuse experiment evaluators."""

    model: str
    output_text: str
    latency_seconds: float
    response_id: str | None
    case_id: str
    eval_name: str


def configure_logging(verbose: bool) -> None:
    """Configure CLI logging."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format="%(levelname)s %(message)s")


def load_environment() -> None:
    """Load local environment variables when python-dotenv is available."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        LOGGER.debug("python-dotenv is not installed; skipping .env loading.")
        return
    load_dotenv()


def require_env(name: str) -> str:
    """Return a required environment variable or raise a setup-focused error."""
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def load_jsonl_cases(path: Path, limit: int | None = None) -> list[EvalCase]:
    """Load eval cases from a JSONL seed file."""
    cases: list[EvalCase] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            payload = json.loads(stripped)
            try:
                cases.append(EvalCase(**payload))
            except TypeError as exc:
                raise ValueError(f"Invalid case schema at {path}:{line_number}: {exc}") from exc
            if limit is not None and len(cases) >= limit:
                break
    return cases


def load_model_configs(path: Path) -> list[ModelConfig]:
    """Load Perplexity model configs from JSON."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    return [ModelConfig(**item) for item in payload["models"]]


def stable_dataset_item_id(dataset_name: str, case_id: str) -> str:
    """Return a deterministic UUID for idempotent Langfuse dataset sync."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{dataset_name}:{case_id}"))


def sync_cases_to_langfuse(
    langfuse: LangfuseLike,
    profile: EvalProfile,
    cases: Iterable[EvalCase],
    cases_path: Path,
) -> None:
    """Create a Langfuse dataset and sync local seed cases into it."""
    try:
        langfuse.create_dataset(
            name=profile.dataset_name,
            description=profile.dataset_description,
            metadata={
                "owner": "portfolio",
                "source": str(cases_path),
                "eval": profile.key,
            },
        )
        LOGGER.info("Created Langfuse dataset %s.", profile.dataset_name)
    except Exception as exc:
        LOGGER.info(
            "Dataset %s already exists or could not be created: %s", profile.dataset_name, exc
        )

    for case in cases:
        try:
            langfuse.create_dataset_item(
                dataset_name=profile.dataset_name,
                id=stable_dataset_item_id(profile.dataset_name, case.id),
                input={
                    "id": case.id,
                    "input": case.input,
                    "instructions": case.instructions,
                    "language_preference": case.language_preference,
                },
                expected_output=case.expected_output,
                metadata=case.metadata,
            )
            LOGGER.info("Synced dataset item %s.", case.id)
        except Exception as exc:
            LOGGER.info("Dataset item %s already exists or could not be synced: %s", case.id, exc)


def case_to_experiment_item(case: EvalCase) -> dict[str, Any]:
    """Convert a local eval case into Langfuse's experiment item shape."""
    return {
        "input": {
            "id": case.id,
            "input": case.input,
            "instructions": case.instructions,
            "language_preference": case.language_preference,
        },
        "expected_output": case.expected_output,
        "metadata": case.metadata,
    }


def extract_item_payload(item: Any) -> tuple[str, str, str, str, dict[str, Any], dict[str, Any]]:
    """Normalize local or Langfuse dataset items into runner fields."""
    if isinstance(item, EvalCase):
        return (
            item.id,
            item.input,
            item.instructions,
            item.language_preference,
            item.expected_output,
            item.metadata,
        )

    if isinstance(item, dict):
        item_input = item.get("input", {})
        if isinstance(item_input, str):
            return (
                item.get("id", "local-item"),
                item_input,
                item.get("instructions", ""),
                item.get("language_preference", "en"),
                item.get("expected_output", {}),
                item.get("metadata", {}),
            )
        return (
            item_input.get("id", item.get("id", "local-item")),
            item_input["input"],
            item_input.get("instructions", ""),
            item_input.get("language_preference", "en"),
            item.get("expected_output", {}),
            item.get("metadata", {}),
        )

    item_input = getattr(item, "input")
    expected_output = getattr(item, "expected_output", {}) or {}
    metadata = getattr(item, "metadata", {}) or {}
    return (
        item_input.get("id", getattr(item, "id", "langfuse-item")),
        item_input["input"],
        item_input.get("instructions", ""),
        item_input.get("language_preference", "en"),
        expected_output,
        metadata,
    )


def extract_message_text(response: Any) -> str:
    """Extract assistant message text from a non-streaming Agent API response."""
    output_text = getattr(response, "output_text", None)
    if output_text:
        return str(output_text)

    chunks: list[str] = []
    for item in getattr(response, "output", []) or []:
        if getattr(item, "type", None) != "message":
            continue
        for content in getattr(item, "content", []) or []:
            text = getattr(content, "text", None)
            if text:
                chunks.append(str(text))
    return "\n".join(chunks) if chunks else str(response)


def collect_response_text(response: Any, stream: bool) -> tuple[str, str | None]:
    """Extract output text and response id from a Perplexity Agent API response."""
    if not stream:
        return extract_message_text(response), getattr(response, "id", None)

    chunks: list[str] = []
    response_id: str | None = None
    for event in response:
        response_id = (
            response_id or getattr(event, "response_id", None) or getattr(event, "id", None)
        )
        if getattr(event, "type", None) == "response.output_text.delta":
            chunks.append(getattr(event, "delta", ""))
    return "".join(chunks), response_id


def call_perplexity_agent(
    *,
    client: Any,
    model: ModelConfig,
    profile: EvalProfile,
    item: Any,
    stream: bool,
    preset: str | None,
) -> AgentResult:
    """Call Perplexity Agent API for one eval item and model."""
    case_id, question, instructions, language_preference, _expected_output, _metadata = (
        extract_item_payload(item)
    )
    started_at = time.perf_counter()
    request: dict[str, Any] = {
        "model": model.id,
        "reasoning": {"effort": model.reasoning_effort},
        "language_preference": language_preference,
        "max_output_tokens": model.max_output_tokens,
        "max_steps": model.max_steps,
        "tools": profile.tools,
        "input": question,
        "instructions": instructions,
        "stream": stream,
    }
    if preset:
        request["preset"] = preset

    response = client.responses.create(**request)
    output, response_id = collect_response_text(response, stream=stream)
    latency_seconds = round(time.perf_counter() - started_at, 3)
    return AgentResult(
        model=model.id,
        output_text=output,
        latency_seconds=latency_seconds,
        response_id=response_id,
        case_id=case_id,
        eval_name=profile.key,
    )


def result_to_jsonable(value: Any) -> Any:
    """Convert Langfuse experiment result objects into JSON-serializable values."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if hasattr(value, "__dict__"):
        return {key: result_to_jsonable(item) for key, item in vars(value).items()}
    if isinstance(value, list):
        return [result_to_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: result_to_jsonable(item) for key, item in value.items()}
    return value


def write_report(
    report_dir: Path, model: ModelConfig, profile: EvalProfile, experiment_result: Any
) -> Path:
    """Write a local JSON report for a model experiment run."""
    report_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    report_path = report_dir / f"{timestamp}_{model.label}.json"
    payload = {
        "eval": profile.key,
        "model": asdict(model),
        "experiment": result_to_jsonable(experiment_result),
    }
    report_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return report_path


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the eval runner CLI parser."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eval", choices=sorted(EVAL_PROFILES), default="people-search")
    parser.add_argument("--cases", type=Path, default=None)
    parser.add_argument("--models", type=Path, default=None)
    parser.add_argument("--dataset-name", default=None)
    parser.add_argument("--reports-dir", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--max-concurrency", type=int, default=1)
    parser.add_argument("--sync-dataset", action="store_true")
    parser.add_argument("--use-langfuse-dataset", action="store_true")
    parser.add_argument("--stream", action="store_true")
    parser.add_argument("--preset", default="fast-search")
    parser.add_argument("--verbose", action="store_true")
    return parser


def run_eval(
    *,
    langfuse: LangfuseLike,
    client: Any,
    profile: EvalProfile,
    cases_path: Path,
    models_path: Path,
    dataset_name: str,
    reports_dir: Path,
    limit: int | None,
    max_concurrency: int,
    sync_dataset: bool,
    use_langfuse_dataset: bool,
    stream: bool,
    preset: str | None,
) -> None:
    """Run one configured eval matrix."""
    profile = EvalProfile(
        **{
            **asdict(profile),
            "dataset_name": dataset_name,
            "cases_path": cases_path,
            "models_path": models_path,
            "reports_dir": reports_dir,
        }
    )
    local_cases = load_jsonl_cases(cases_path, limit=limit)
    models = load_model_configs(models_path)

    if sync_dataset:
        sync_cases_to_langfuse(langfuse, profile, local_cases, cases_path)

    if use_langfuse_dataset:
        dataset = langfuse.get_dataset(dataset_name)
        data = list(dataset.items)
        if limit is not None:
            data = data[:limit]
    else:
        data = [case_to_experiment_item(case) for case in local_cases]

    item_evaluators = get_item_evaluators(profile.evaluator_set)
    run_evaluators = get_run_evaluators(profile.evaluator_set)

    LOGGER.info("Running %s cases across %s models for %s.", len(data), len(models), profile.key)
    for model in models:
        LOGGER.info("Starting experiment for %s.", model.id)

        def task(*, item: Any, **_: Any) -> dict[str, Any]:
            """Run one Perplexity Agent API task for the current model."""
            return asdict(
                call_perplexity_agent(
                    client=client,
                    model=model,
                    profile=profile,
                    item=item,
                    stream=stream,
                    preset=preset,
                )
            )

        experiment_result = langfuse.run_experiment(
            name=f"{profile.experiment_name_prefix}-{model.label}",
            description=profile.experiment_description,
            data=data,
            task=task,
            evaluators=item_evaluators,
            run_evaluators=run_evaluators,
            max_concurrency=max_concurrency,
            metadata={
                "model": model.id[:200],
                "feature": profile.metadata_feature,
                "preset": str(preset or "")[:200],
            },
        )
        report_path = write_report(reports_dir, model, profile, experiment_result)
        LOGGER.info("Finished %s. Local report: %s", model.id, report_path)
        dataset_run_url = getattr(experiment_result, "dataset_run_url", None)
        if dataset_run_url:
            LOGGER.info("Langfuse run: %s", dataset_run_url)

    langfuse.flush()
    LOGGER.info("All experiments finished and Langfuse events flushed.")


def main() -> None:
    """Run the selected search eval matrix."""
    args = build_arg_parser().parse_args()
    configure_logging(args.verbose)
    load_environment()

    from langfuse import Langfuse
    from perplexity import Perplexity

    profile = resolve_profile(args.eval)
    api_key = require_env("PLEX_SANDBOX")
    run_eval(
        langfuse=Langfuse(),
        client=Perplexity(api_key=api_key),
        profile=profile,
        cases_path=args.cases or profile.cases_path,
        models_path=args.models or profile.models_path,
        dataset_name=args.dataset_name or profile.dataset_name,
        reports_dir=args.reports_dir or profile.reports_dir,
        limit=args.limit,
        max_concurrency=args.max_concurrency,
        sync_dataset=args.sync_dataset,
        use_langfuse_dataset=args.use_langfuse_dataset,
        stream=args.stream,
        preset=args.preset or None,
    )


if __name__ == "__main__":
    main()
