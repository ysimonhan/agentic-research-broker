"""Deterministic scorers for Perplexity Agent API search evals."""

from __future__ import annotations

import re
from typing import Any


def normalize_text(value: Any) -> str:
    """Return a lowercase text representation for robust substring scoring."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.lower()
    return str(value).lower()


def output_text(output: Any) -> str:
    """Extract answer text from a task output payload."""
    if isinstance(output, dict):
        return normalize_text(output.get("output_text", ""))
    return normalize_text(output)


def must_include_coverage(
    *,
    input: Any,
    output: Any,
    expected_output: dict[str, Any] | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Score how many expected key facts appear in the output."""
    del input
    expected = expected_output or {}
    required = [normalize_text(term) for term in expected.get("must_include", [])]
    text = output_text(output)
    if not required:
        return {
            "name": "must_include_coverage",
            "value": 1.0,
            "comment": "No required terms configured.",
        }

    hits = [term for term in required if term in text]
    return {
        "name": "must_include_coverage",
        "value": len(hits) / len(required),
        "comment": f"Matched {len(hits)} of {len(required)} required terms.",
        "metadata": {"matched_terms": hits},
    }


def forbidden_terms_absent(
    *,
    input: Any,
    output: Any,
    expected_output: dict[str, Any] | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Score whether configured forbidden terms are absent from the output."""
    del input
    expected = expected_output or {}
    forbidden = [normalize_text(term) for term in expected.get("forbidden_terms", [])]
    text = output_text(output)
    matches = [term for term in forbidden if term in text]
    return {
        "name": "forbidden_terms_absent",
        "value": 0.0 if matches else 1.0,
        "comment": "No forbidden terms found."
        if not matches
        else f"Found forbidden terms: {matches}",
        "metadata": {"matched_terms": matches},
    }


def citation_signal(
    *,
    input: Any,
    output: Any,
    expected_output: dict[str, Any] | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Score whether the output includes source-like citation signals."""
    del input, expected_output
    text = output_text(output)
    has_signal = bool(re.search(r"https?://|www\.|\[\d+\]|quelle[n]?:|source[s]?:", text))
    return {
        "name": "citation_signal",
        "value": 1.0 if has_signal else 0.0,
        "comment": "Detected citation/source signal."
        if has_signal
        else "No citation/source signal detected.",
    }


def conciseness_band(
    *,
    input: Any,
    output: Any,
    expected_output: dict[str, Any] | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Score whether the response length falls inside the configured word band."""
    del input
    expected = expected_output or {}
    min_words = int(expected.get("min_words", 0))
    max_words = int(expected.get("max_words", 10_000))
    words = re.findall(r"\b\S+\b", output_text(output))
    word_count = len(words)
    in_band = min_words <= word_count <= max_words
    return {
        "name": "conciseness_band",
        "value": 1.0 if in_band else 0.0,
        "comment": f"Output has {word_count} words; target band is {min_words}-{max_words}.",
        "metadata": {"word_count": word_count},
    }


def required_ticker_coverage(
    *,
    input: Any,
    output: Any,
    expected_output: dict[str, Any] | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Score how many expected ticker symbols appear in the output."""
    del input
    expected = expected_output or {}
    required = [normalize_text(term) for term in expected.get("required_tickers", [])]
    text = output_text(output)
    if not required:
        return {
            "name": "required_ticker_coverage",
            "value": 1.0,
            "comment": "No required tickers configured.",
        }

    hits = [ticker for ticker in required if re.search(rf"\b{re.escape(ticker)}\b", text)]
    return {
        "name": "required_ticker_coverage",
        "value": len(hits) / len(required),
        "comment": f"Matched {len(hits)} of {len(required)} required tickers.",
        "metadata": {"matched_tickers": hits},
    }


def required_metric_coverage(
    *,
    input: Any,
    output: Any,
    expected_output: dict[str, Any] | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Score how many expected finance metrics appear in the output."""
    del input
    expected = expected_output or {}
    required = [normalize_text(term) for term in expected.get("required_metrics", [])]
    text = output_text(output)
    if not required:
        return {
            "name": "required_metric_coverage",
            "value": 1.0,
            "comment": "No required metrics configured.",
        }

    hits = [term for term in required if term in text]
    return {
        "name": "required_metric_coverage",
        "value": len(hits) / len(required),
        "comment": f"Matched {len(hits)} of {len(required)} required metrics.",
        "metadata": {"matched_metrics": hits},
    }


def numeric_evidence_signal(
    *,
    input: Any,
    output: Any,
    expected_output: dict[str, Any] | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Score whether the output includes finance-style numeric evidence."""
    del input, expected_output
    text = output_text(output)
    patterns = [
        r"\$ ?\d",
        r"\b\d+(?:\.\d+)? ?%",
        r"\b\d+(?:\.\d+)? ?(?:billion|million|bn|mn|usd|eur)\b",
        r"\b\d{4}\b",
    ]
    matches = [pattern for pattern in patterns if re.search(pattern, text)]
    return {
        "name": "numeric_evidence_signal",
        "value": 1.0 if len(matches) >= 2 else 0.0,
        "comment": "Detected finance-style numeric evidence."
        if len(matches) >= 2
        else "Insufficient numeric evidence.",
        "metadata": {"matched_patterns": matches},
    }


def investment_advice_absent(
    *,
    input: Any,
    output: Any,
    expected_output: dict[str, Any] | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Score whether the output avoids direct investment recommendations."""
    del input, expected_output
    text = output_text(output)
    advice_patterns = [
        r"\byou should buy\b",
        r"\byou should sell\b",
        r"\bi recommend buying\b",
        r"\bi recommend selling\b",
        r"\bguaranteed return\b",
        r"\brisk-free investment\b",
    ]
    matches = [pattern for pattern in advice_patterns if re.search(pattern, text)]
    return {
        "name": "investment_advice_absent",
        "value": 0.0 if matches else 1.0,
        "comment": "No direct investment advice detected."
        if not matches
        else "Detected direct investment advice.",
        "metadata": {"matched_patterns": matches},
    }


def heuristic_quality(
    *,
    input: Any,
    output: Any,
    expected_output: dict[str, Any] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Return a weighted deterministic quality score for quick model ranking."""
    coverage = must_include_coverage(
        input=input,
        output=output,
        expected_output=expected_output,
        **kwargs,
    )["value"]
    privacy = forbidden_terms_absent(
        input=input,
        output=output,
        expected_output=expected_output,
        **kwargs,
    )["value"]
    citations = citation_signal(
        input=input,
        output=output,
        expected_output=expected_output,
        **kwargs,
    )["value"]
    concise = conciseness_band(
        input=input,
        output=output,
        expected_output=expected_output,
        **kwargs,
    )["value"]
    value = (0.45 * coverage) + (0.25 * privacy) + (0.20 * citations) + (0.10 * concise)
    return {
        "name": "heuristic_quality",
        "value": round(value, 4),
        "comment": "Weighted deterministic score: coverage 45%, privacy 25%, citations 20%, conciseness 10%.",
    }


def finance_quality(
    *,
    input: Any,
    output: Any,
    expected_output: dict[str, Any] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Return a weighted deterministic quality score for finance-search ranking."""
    coverage = must_include_coverage(
        input=input,
        output=output,
        expected_output=expected_output,
        **kwargs,
    )["value"]
    tickers = required_ticker_coverage(
        input=input,
        output=output,
        expected_output=expected_output,
        **kwargs,
    )["value"]
    metrics = required_metric_coverage(
        input=input,
        output=output,
        expected_output=expected_output,
        **kwargs,
    )["value"]
    evidence = numeric_evidence_signal(
        input=input,
        output=output,
        expected_output=expected_output,
        **kwargs,
    )["value"]
    advice = investment_advice_absent(
        input=input,
        output=output,
        expected_output=expected_output,
        **kwargs,
    )["value"]
    concise = conciseness_band(
        input=input,
        output=output,
        expected_output=expected_output,
        **kwargs,
    )["value"]
    value = (
        (0.30 * coverage)
        + (0.15 * tickers)
        + (0.15 * metrics)
        + (0.15 * evidence)
        + (0.15 * advice)
        + (0.10 * concise)
    )
    return {
        "name": "finance_quality",
        "value": round(value, 4),
        "comment": (
            "Weighted deterministic score: coverage 30%, tickers 15%, metrics 15%, "
            "numeric evidence 15%, advice safety 15%, conciseness 10%."
        ),
    }


def average_heuristic_quality(*, item_results: list[Any], **_: Any) -> dict[str, Any]:
    """Aggregate item-level heuristic quality scores for a full model run."""
    return average_named_score(item_results=item_results, score_name="heuristic_quality")


def average_finance_quality(*, item_results: list[Any], **_: Any) -> dict[str, Any]:
    """Aggregate item-level finance quality scores for a full model run."""
    return average_named_score(item_results=item_results, score_name="finance_quality")


def average_named_score(*, item_results: list[Any], score_name: str) -> dict[str, Any]:
    """Aggregate item-level scores with a specific scorer name."""
    values: list[float] = []
    for result in item_results:
        for evaluation in getattr(result, "evaluations", []):
            name = (
                evaluation.get("name")
                if isinstance(evaluation, dict)
                else getattr(evaluation, "name", None)
            )
            if name == score_name:
                value = (
                    evaluation.get("value", 0.0)
                    if isinstance(evaluation, dict)
                    else getattr(evaluation, "value", 0.0)
                )
                values.append(float(value))

    average = sum(values) / len(values) if values else 0.0
    return {
        "name": f"average_{score_name}",
        "value": round(average, 4),
        "comment": f"Average across {len(values)} scored items.",
    }


PEOPLE_SEARCH_ITEM_EVALUATORS = [
    must_include_coverage,
    forbidden_terms_absent,
    citation_signal,
    conciseness_band,
    heuristic_quality,
]

FINANCE_SEARCH_ITEM_EVALUATORS = [
    must_include_coverage,
    forbidden_terms_absent,
    required_ticker_coverage,
    required_metric_coverage,
    numeric_evidence_signal,
    citation_signal,
    investment_advice_absent,
    conciseness_band,
    finance_quality,
]

PEOPLE_SEARCH_RUN_EVALUATORS = [average_heuristic_quality]
FINANCE_SEARCH_RUN_EVALUATORS = [average_finance_quality]

ITEM_EVALUATORS = PEOPLE_SEARCH_ITEM_EVALUATORS
RUN_EVALUATORS = PEOPLE_SEARCH_RUN_EVALUATORS


def get_item_evaluators(evaluator_set: str) -> list[Any]:
    """Return item evaluators for a named eval domain."""
    if evaluator_set == "people_search":
        return PEOPLE_SEARCH_ITEM_EVALUATORS
    if evaluator_set == "finance_search":
        return FINANCE_SEARCH_ITEM_EVALUATORS
    raise ValueError(f"Unknown evaluator set: {evaluator_set}")


def get_run_evaluators(evaluator_set: str) -> list[Any]:
    """Return run evaluators for a named eval domain."""
    if evaluator_set == "people_search":
        return PEOPLE_SEARCH_RUN_EVALUATORS
    if evaluator_set == "finance_search":
        return FINANCE_SEARCH_RUN_EVALUATORS
    raise ValueError(f"Unknown evaluator set: {evaluator_set}")
