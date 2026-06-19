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
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path
from typing import Any, Protocol

from r_evals.perplexity.profiles import EVAL_PROFILES, EvalProfile, resolve_profile
from r_evals.perplexity.scorers import get_item_evaluators, get_run_evaluators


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
    error: str | None = None
    error_type: str | None = None
    tools_used: list[str] = field(default_factory=list)
    tool_output_items: list[dict[str, Any]] = field(default_factory=list)


TOOL_OUTPUT_TYPES: dict[str, str] = {
    "fetch_url_result": "fetch_url",
    "fetch_url_results": "fetch_url",
    "finance_results": "finance_search",
    "people_search_results": "people_search",
    "search_results": "web_search",
    "web_search_results": "web_search",
}


@dataclass(frozen=True)
class LocalExperimentItemResult:
    """Local item result compatible with Langfuse experiment result reports."""

    item: Any
    output: Any
    evaluations: list[Any]
    trace_id: str | None
    dataset_run_id: str | None


@dataclass(frozen=True)
class LocalExperimentResult:
    """Local experiment result used when Langfuse tracing is unavailable."""

    name: str
    run_name: str
    description: str | None
    item_results: list[LocalExperimentItemResult]
    run_evaluations: list[Any]
    experiment_id: str
    dataset_run_id: str | None = None
    dataset_run_url: str | None = None


class LocalExperimentRunner:
    """Minimal Langfuse-compatible runner for local JSON report generation."""

    def create_dataset(self, **_: Any) -> None:
        """Ignore dataset creation in local-only mode."""

    def create_dataset_item(self, **_: Any) -> None:
        """Ignore dataset item creation in local-only mode."""

    def get_dataset(self, name: str) -> Any:
        """Fail clearly because local-only mode cannot read remote datasets."""
        raise RuntimeError(f"Langfuse dataset {name!r} is unavailable in local-only mode.")

    def flush(self) -> None:
        """No-op flush for local-only mode."""

    def run_experiment(
        self,
        *,
        name: str,
        description: str | None = None,
        data: list[Any],
        task: Any,
        evaluators: list[Any],
        run_evaluators: list[Any],
        **_: Any,
    ) -> LocalExperimentResult:
        """Run a local experiment without exporting traces or scores."""
        item_results: list[LocalExperimentItemResult] = []
        for index, item in enumerate(data):
            try:
                output = task(item=item)
                evaluations = run_item_evaluators(evaluators=evaluators, item=item, output=output)
                item_results.append(
                    LocalExperimentItemResult(
                        item=item,
                        output=output,
                        evaluations=evaluations,
                        trace_id=f"local-{index}",
                        dataset_run_id=None,
                    )
                )
            except Exception as exc:
                LOGGER.error("Local experiment item %s failed: %s", index, exc)

        run_evaluations = []
        for evaluator in run_evaluators:
            result = evaluator(item_results=item_results)
            run_evaluations.extend(result if isinstance(result, list) else [result])

        return LocalExperimentResult(
            name=name,
            run_name=f"{name} - {datetime.now(UTC).isoformat()}",
            description=description,
            item_results=item_results,
            run_evaluations=run_evaluations,
            experiment_id=f"local-{uuid.uuid4().hex[:16]}",
        )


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


def summarize_exception(exc: Exception) -> str:
    """Return a concise, log-safe exception summary."""
    message = str(exc)
    if "Invalid credentials. Confirm that you've configured the correct host." in message:
        return "Invalid credentials. Confirm that LANGFUSE_BASE_URL matches the key pair."
    if len(message) > 300:
        message = f"{message[:297]}..."
    return f"{type(exc).__name__}: {message}"


def read_field(value: Any, name: str, default: Any = None) -> Any:
    """Read a field from either a dict-like or attribute-style object."""
    if isinstance(value, dict):
        return value.get(name, default)
    try:
        return getattr(value, name, default)
    except (AttributeError, TypeError):
        return default


def coerce_langfuse_evaluation(value: Any) -> Any:
    """Convert local dict score payloads into Langfuse Evaluation objects."""
    if not isinstance(value, dict):
        return value

    from langfuse import Evaluation

    return Evaluation(
        name=str(value["name"]),
        value=value["value"],
        comment=value.get("comment"),
        metadata=value.get("metadata"),
        data_type=value.get("data_type"),
        config_id=value.get("config_id"),
    )


def wrap_langfuse_evaluator(evaluator: Any) -> Any:
    """Wrap a local evaluator so Langfuse receives object-style Evaluation results."""

    @wraps(evaluator)
    def wrapped_evaluator(**kwargs: Any) -> Any:
        result = evaluator(**kwargs)
        if isinstance(result, list):
            return [coerce_langfuse_evaluation(item) for item in result]
        return coerce_langfuse_evaluation(result)

    return wrapped_evaluator


def experiment_item_input(item: Any) -> Any:
    """Return the input payload from a local or Langfuse experiment item."""
    return item.get("input") if isinstance(item, dict) else getattr(item, "input", None)


def experiment_item_expected_output(item: Any) -> Any:
    """Return expected output from a local or Langfuse experiment item."""
    return (
        item.get("expected_output")
        if isinstance(item, dict)
        else getattr(item, "expected_output", None)
    )


def experiment_item_metadata(item: Any) -> Any:
    """Return metadata from a local or Langfuse experiment item."""
    return item.get("metadata") if isinstance(item, dict) else getattr(item, "metadata", None)


def run_item_evaluators(*, evaluators: list[Any], item: Any, output: Any) -> list[Any]:
    """Run item evaluators using the same fields Langfuse passes to them."""
    evaluations: list[Any] = []
    for evaluator in evaluators:
        result = evaluator(
            input=experiment_item_input(item),
            output=output,
            expected_output=experiment_item_expected_output(item),
            metadata=experiment_item_metadata(item),
        )
        evaluations.extend(result if isinstance(result, list) else [result])
    return evaluations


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
    output_text = read_field(response, "output_text")
    if output_text:
        return str(output_text)

    chunks: list[str] = []
    for item in read_field(response, "output", []) or []:
        if read_field(item, "type") != "message":
            continue
        for content in read_field(item, "content", []) or []:
            text = read_field(content, "text")
            if text:
                chunks.append(str(text))
    return "\n".join(chunks) if chunks else ""


def collect_response_text(response: Any, stream: bool) -> tuple[str, str | None]:
    """Extract output text and response id from a Perplexity Agent API response."""
    if not stream:
        return extract_message_text(response), read_field(response, "id")

    chunks: list[str] = []
    response_id: str | None = None
    for event in response:
        response_id = response_id or read_field(event, "response_id") or read_field(event, "id")
        if read_field(event, "type") == "response.output_text.delta":
            chunks.append(read_field(event, "delta", ""))
    return "".join(chunks), response_id


def count_tool_results(item: Any) -> int:
    """Return a compact result count for a Perplexity tool output item."""
    content = read_field(item, "content")
    if content is None:
        content = read_field(item, "results")

    if isinstance(content, list):
        return len(content)
    if isinstance(content, dict):
        for key in ("results", "items", "data"):
            nested = content.get(key)
            if isinstance(nested, list):
                return len(nested)
        return 1 if content else 0
    return 1 if content else 0


def extract_tool_metadata(response: Any) -> dict[str, Any]:
    """Extract compact tool usage metadata from a non-streaming Agent API response."""
    tools_used: list[str] = []
    tool_output_items: list[dict[str, Any]] = []

    for item in read_field(response, "output", []) or []:
        item_type = read_field(item, "type")
        tool_name = TOOL_OUTPUT_TYPES.get(str(item_type))
        if not tool_name:
            continue

        if tool_name not in tools_used:
            tools_used.append(tool_name)
        tool_output_items.append(
            {
                "type": item_type,
                "result_count": count_tool_results(item),
            }
        )

    return {
        "tools_used": tools_used,
        "tool_output_items": tool_output_items,
    }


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

    latency_seconds = round(time.perf_counter() - started_at, 3)
    try:
        response = client.responses.create(**request)
        output, response_id = collect_response_text(response, stream=stream)
        tool_metadata = extract_tool_metadata(response) if not stream else {}
        latency_seconds = round(time.perf_counter() - started_at, 3)
        return AgentResult(
            model=model.id,
            output_text=output,
            latency_seconds=latency_seconds,
            response_id=response_id,
            case_id=case_id,
            eval_name=profile.key,
            tools_used=tool_metadata.get("tools_used", []),
            tool_output_items=tool_metadata.get("tool_output_items", []),
        )
    except Exception as exc:
        latency_seconds = round(time.perf_counter() - started_at, 3)
        LOGGER.warning(
            "Perplexity item %s failed for %s; captured in report: %s",
            case_id,
            model.id,
            summarize_exception(exc),
        )
        return AgentResult(
            model=model.id,
            output_text="",
            latency_seconds=latency_seconds,
            response_id=None,
            case_id=case_id,
            eval_name=profile.key,
            error=str(exc),
            error_type=type(exc).__name__,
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


def build_langfuse_runner(*, require_langfuse: bool) -> LangfuseLike:
    """Return a Langfuse client or local-only runner when auth is unavailable."""
    from langfuse import Langfuse

    langfuse = Langfuse()
    try:
        if langfuse.auth_check():
            return langfuse
    except Exception as exc:
        if require_langfuse:
            raise RuntimeError(f"Langfuse authentication failed: {exc}") from exc
        LOGGER.warning(
            "Langfuse authentication failed; using local-only reports: %s",
            summarize_exception(exc),
        )
        try:
            langfuse.flush()
        except Exception:
            LOGGER.debug("Ignoring Langfuse flush failure after auth check.", exc_info=True)

    return LocalExperimentRunner()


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
    parser.add_argument("--preset", default=None)
    parser.add_argument("--require-langfuse", action="store_true")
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

    item_evaluators = [
        wrap_langfuse_evaluator(item) for item in get_item_evaluators(profile.evaluator_set)
    ]
    run_evaluators = [
        wrap_langfuse_evaluator(item) for item in get_run_evaluators(profile.evaluator_set)
    ]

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
    if isinstance(langfuse, LocalExperimentRunner):
        LOGGER.info("All experiments finished in local-only mode.")
    else:
        LOGGER.info("All experiments finished and Langfuse events flushed.")


def main() -> None:
    """Run the selected search eval matrix."""
    args = build_arg_parser().parse_args()
    configure_logging(args.verbose)
    load_environment()

    from perplexity import Perplexity

    profile = resolve_profile(args.eval)
    api_key = require_env("PLEX_SANDBOX")
    run_eval(
        langfuse=build_langfuse_runner(require_langfuse=args.require_langfuse),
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
