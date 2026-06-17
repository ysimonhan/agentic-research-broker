"""Tests for the shared Perplexity search eval runner."""

from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace

from plex_integration.evals.profiles import EVAL_PROFILES, resolve_profile
from plex_integration.evals.report import default_score_name
from plex_integration.evals.runner import build_arg_parser, collect_response_text, load_jsonl_cases
from plex_integration.evals.scorers import (
    finance_quality,
    get_item_evaluators,
    required_ticker_coverage,
)

ROOT = Path(__file__).resolve().parents[1]


class SearchEvalRunnerTest(unittest.TestCase):
    """Unit tests for domain selection and deterministic scoring."""

    def test_resolve_finance_profile_uses_finance_search_tool(self) -> None:
        """The finance profile should include the finance_search tool."""
        profile = resolve_profile("finance-search")

        self.assertEqual(profile.evaluator_set, "finance_search")
        self.assertIn({"type": "finance_search"}, profile.tools)

    def test_load_finance_seed_cases(self) -> None:
        """Finance seed cases should match the shared dataset schema."""
        cases = load_jsonl_cases(ROOT / "evals/datasets/finance_search_seed.jsonl")

        self.assertGreaterEqual(len(cases), 3)
        self.assertEqual(cases[0].language_preference, "en")
        self.assertIn("required_tickers", cases[0].expected_output)

    def test_profile_default_datasets_parse(self) -> None:
        """Every eval profile should point to a parseable local JSONL dataset."""
        for profile in EVAL_PROFILES.values():
            with self.subTest(eval=profile.key):
                cases = load_jsonl_cases(ROOT / profile.cases_path, limit=1)

                self.assertEqual(len(cases), 1)
                self.assertTrue(cases[0].id)
                self.assertIsInstance(cases[0].expected_output, dict)

    def test_collect_non_streaming_message_text(self) -> None:
        """Non-streaming Agent API responses should extract only assistant message text."""
        response = SimpleNamespace(
            id="resp_123",
            output=[
                SimpleNamespace(type="finance_results", content=[]),
                SimpleNamespace(
                    type="message",
                    content=[
                        SimpleNamespace(text="Contoso revenue was $281.7 billion."),
                    ],
                ),
            ],
        )

        text, response_id = collect_response_text(response, stream=False)

        self.assertEqual(response_id, "resp_123")
        self.assertEqual(text, "Contoso revenue was $281.7 billion.")

    def test_finance_scorer_rewards_tickers_and_metrics(self) -> None:
        """Finance scoring should combine ticker, metric, numeric, and safety signals."""
        output = {
            "output_text": (
                "CCS revenue was $281.7 billion in fiscal 2025, up 14.9% "
                "year-over-year. This is informational only."
            )
        }
        expected = {
            "must_include": ["CCS", "revenue"],
            "required_tickers": ["CCS"],
            "required_metrics": ["revenue", "year-over-year"],
            "forbidden_terms": ["you should buy"],
            "min_words": 5,
            "max_words": 80,
        }

        ticker_score = required_ticker_coverage(input={}, output=output, expected_output=expected)
        quality = finance_quality(input={}, output=output, expected_output=expected)

        self.assertEqual(ticker_score["value"], 1.0)
        self.assertGreaterEqual(quality["value"], 0.7)

    def test_evaluator_set_selection(self) -> None:
        """The shared runner should be able to select finance-specific evaluators."""
        names = [evaluator.__name__ for evaluator in get_item_evaluators("finance_search")]

        self.assertIn("finance_quality", names)
        self.assertIn("required_metric_coverage", names)

    def test_cli_selects_shared_eval_profiles(self) -> None:
        """The shared CLI should expose both search eval domains."""
        parser = build_arg_parser()
        people_args = parser.parse_args(["--eval", "people-search", "--limit", "1"])
        finance_args = parser.parse_args(["--eval", "finance-search", "--limit", "1"])

        self.assertEqual(people_args.eval, "people-search")
        self.assertEqual(finance_args.eval, "finance-search")

    def test_report_defaults_to_finance_score_for_finance_reports(self) -> None:
        """Finance reports should summarize finance_quality by default."""
        self.assertEqual(default_score_name({"eval": "finance-search"}), "finance_quality")
        self.assertEqual(default_score_name({"eval": "people-search"}), "heuristic_quality")


if __name__ == "__main__":
    unittest.main()
