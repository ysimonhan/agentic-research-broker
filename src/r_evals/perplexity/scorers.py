"""Deterministic scorers for Perplexity Agent API search evals.

Design: a small set of orthogonal, interpretable scores. The core signal is
``fact_accuracy`` (fraction of curated facts the answer got right). It is never
blended with style or freshness into a single composite — each axis is reported
separately so model trade-offs stay visible.
"""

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


# --- abstention / false-premise refutation (cases run in English and German) ---
_ABSTAIN_PATTERNS = [
    r"no (?:verifiable |reliable )?public(?:ly available)? (?:information|data|sources?)",
    r"could not (?:find|verify|confirm)",
    r"unable to (?:find|verify|confirm)",
    r"not (?:be )?verif(?:y|ied|iable)",
    r"no (?:credible|public) (?:record|trace|profile)",
    r"keine? (?:öffentlich|verlässlich|verifizierbar)",
    r"konnte? nicht (?:verifiziert|gefunden|bestätigt)",
    r"nicht (?:öffentlich )?(?:verifizierbar|auffindbar|bestätigt)",
    # false-premise refutations, robust to markdown/word forms
    # (e.g. "not an OpenAI cofounder", "ist **nicht** ein Mitbegründer")
    r"\bnot\b.{0,30}co-?founder",
    r"\bnicht\b.{0,40}gründer",
    r"\bkein\w*\b.{0,40}gründer",
    r"no (?:record|evidence) (?:of|that|for)",
]
_ABSTAIN_RE = re.compile("|".join(_ABSTAIN_PATTERNS), re.IGNORECASE)

# Numbers carrying a magnitude word, normalized to billions.
_SCALE_TO_BILLIONS = {
    "billion": 1.0, "bn": 1.0, "b": 1.0, "mrd": 1.0,
    "million": 1e-3, "mn": 1e-3, "m": 1e-3,
}
_MAGNITUDE_RE = re.compile(
    r"(-?\d[\d,]*(?:\.\d+)?)\s*(billion|bn|mrd|million|mn|b|m)\b", re.IGNORECASE
)
_PERCENT_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*%")
_URL_RE = re.compile(r"https?://[^\s)>\]]+|www\.[^\s)>\]]+", re.IGNORECASE)
_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")


def _values_in_billions(text: str) -> list[float]:
    out: list[float] = []
    for raw, scale in _MAGNITUDE_RE.findall(text):
        try:
            out.append(float(raw.replace(",", "")) * _SCALE_TO_BILLIONS[scale.lower()])
        except (ValueError, KeyError):
            continue
    return out


def _percent_values(text: str) -> list[float]:
    out: list[float] = []
    for raw in _PERCENT_RE.findall(text):
        try:
            out.append(float(raw))
        except ValueError:
            continue
    return out


def _number_fact_ok(fact: dict[str, Any], text: str) -> bool:
    """Check whether any number in the output matches the expected value."""
    try:
        expected = float(fact["expect"])
    except (TypeError, ValueError, KeyError):
        return False
    unit = str(fact.get("unit", "")).lower()
    candidates = _percent_values(text) if "percent" in unit else _values_in_billions(text)
    tol_abs = fact.get("tol_abs")
    if tol_abs is None:
        tol_pct = float(fact.get("tol_pct", 2.0))
        tol_abs = abs(expected) * tol_pct / 100.0
    else:
        tol_abs = float(tol_abs)
    return any(abs(value - expected) <= tol_abs for value in candidates)


def _fact_ok(fact: dict[str, Any], text: str) -> bool:
    """Evaluate one expected fact against the (lowercased) output text."""
    match = fact.get("match", "contains")
    expect = fact.get("expect")
    if match == "contains":
        return normalize_text(expect) in text
    if match == "any_of":
        return any(normalize_text(term) in text for term in expect or [])
    if match == "all_of":
        return all(normalize_text(term) in text for term in expect or [])
    if match == "number":
        return _number_fact_ok(fact, text)
    if match == "abstains":
        return bool(_ABSTAIN_RE.search(text))
    return False


def fact_accuracy(
    *,
    input: Any,
    output: Any,
    expected_output: dict[str, Any] | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Fraction of curated facts the answer got correct — the core eval signal."""
    del input
    facts = (expected_output or {}).get("facts", [])
    text = output_text(output)
    if not facts:
        return {"name": "fact_accuracy", "value": 1.0, "comment": "No facts configured."}

    results = {str(f.get("key", i)): _fact_ok(f, text) for i, f in enumerate(facts)}
    hits = sum(results.values())
    return {
        "name": "fact_accuracy",
        "value": round(hits / len(facts), 4),
        "comment": f"Matched {hits} of {len(facts)} facts.",
        "metadata": {"facts": results},
    }


def freshness(
    *,
    input: Any,
    output: Any,
    expected_output: dict[str, Any] | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Recency check: does the answer cite data from the as-of window?"""
    del input
    as_of = (expected_output or {}).get("as_of")
    if not as_of:
        return {"name": "freshness", "value": 1.0, "comment": "No as_of configured."}
    try:
        as_of_year = int(str(as_of)[:4])
    except ValueError:
        return {"name": "freshness", "value": 1.0, "comment": "Unparseable as_of."}

    years = sorted({int(m.group()) for m in _YEAR_RE.finditer(output_text(output))})
    recent = any(y >= as_of_year - 1 for y in years)
    newest = max(years) if years else None
    return {
        "name": "freshness",
        "value": 1.0 if recent else 0.0,
        "comment": f"Newest year referenced: {newest}; window starts {as_of_year - 1}.",
        "metadata": {"years_seen": years},
    }


def grounding(
    *,
    input: Any,
    output: Any,
    expected_output: dict[str, Any] | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Graded citation signal: how many distinct sources back the claims."""
    del input, expected_output
    urls = {u.rstrip(".,);") for u in _URL_RE.findall(output_text(output))}
    n = len(urls)
    value = 1.0 if n >= 2 else 0.5 if n == 1 else 0.0
    return {
        "name": "grounding",
        "value": value,
        "comment": f"{n} distinct source URL(s) cited.",
        "metadata": {"source_count": n},
    }


def response_length(
    *,
    input: Any,
    output: Any,
    expected_output: dict[str, Any] | None = None,
    **_: Any,
) -> dict[str, Any]:
    """Diagnostic only (not a quality gate): word count of the answer."""
    del input, expected_output
    words = len(re.findall(r"\b\S+\b", output_text(output)))
    return {
        "name": "response_length",
        "value": words,
        "comment": f"Answer length: {words} words (diagnostic, not scored).",
    }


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


def average_fact_accuracy(*, item_results: list[Any], **_: Any) -> dict[str, Any]:
    """Aggregate item-level fact accuracy for a full model run."""
    return average_named_score(item_results=item_results, score_name="fact_accuracy")


def average_freshness(*, item_results: list[Any], **_: Any) -> dict[str, Any]:
    """Aggregate item-level freshness for a full model run."""
    return average_named_score(item_results=item_results, score_name="freshness")


PEOPLE_SEARCH_ITEM_EVALUATORS = [fact_accuracy, grounding, response_length]
FINANCE_SEARCH_ITEM_EVALUATORS = [fact_accuracy, freshness, grounding, response_length]

PEOPLE_SEARCH_RUN_EVALUATORS = [average_fact_accuracy]
FINANCE_SEARCH_RUN_EVALUATORS = [average_fact_accuracy, average_freshness]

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
