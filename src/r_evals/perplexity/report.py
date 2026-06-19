# /// script
# requires-python = ">=3.11"
# ///

"""Summarize local Perplexity search eval reports."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any


LOGGER = logging.getLogger(__name__)


def configure_logging() -> None:
    """Configure concise CLI logging."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")


def find_scores(payload: Any, score_name: str) -> list[float]:
    """Recursively find numeric score values with a matching name."""
    scores: list[float] = []
    if isinstance(payload, dict):
        if payload.get("name") == score_name and isinstance(payload.get("value"), (int, float)):
            scores.append(float(payload["value"]))
        for value in payload.values():
            scores.extend(find_scores(value, score_name))
    elif isinstance(payload, list):
        for item in payload:
            scores.extend(find_scores(item, score_name))
    return scores


def default_score_name(payload: dict[str, Any]) -> str:
    """Return the default aggregate score name for a report payload.

    Both domains now rank on fact accuracy; other axes (freshness, grounding)
    are reported separately and selectable via ``--score``.
    """
    del payload
    return "fact_accuracy"


def summarize_report(path: Path, score_name: str | None) -> dict[str, Any]:
    """Summarize one JSON report file."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    resolved_score_name = score_name or default_score_name(payload)
    scores = find_scores(payload, resolved_score_name)
    return {
        "path": str(path),
        "eval": payload.get("eval", "people-search"),
        "model": payload.get("model", {}).get("id", "unknown"),
        "score_name": resolved_score_name,
        "score_count": len(scores),
        "average": round(sum(scores) / len(scores), 4) if scores else 0.0,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the report CLI parser."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports-dir", type=Path, default=Path("evals/perplexity/reports"))
    parser.add_argument("--score", default=None)
    return parser


def main() -> None:
    """Print a compact summary of local eval reports."""
    configure_logging()
    args = build_arg_parser().parse_args()
    reports = sorted(args.reports_dir.glob("**/*.json"))
    if not reports:
        LOGGER.info("No reports found in %s.", args.reports_dir)
        return

    for report in reports:
        LOGGER.info(json.dumps(summarize_report(report, args.score), ensure_ascii=False))


if __name__ == "__main__":
    main()
