"""Tests for the shared Perplexity search eval runner."""

from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace

from r_evals.perplexity.profiles import EVAL_PROFILES, resolve_profile
from r_evals.perplexity.report import default_score_name
from r_evals.perplexity.runner import (
    build_arg_parser,
    collect_response_text,
    extract_tool_metadata,
    load_jsonl_cases,
    LocalExperimentRunner,
    wrap_langfuse_evaluator,
)
from r_evals.perplexity.scorers import (
    average_named_score,
    fact_accuracy,
    freshness,
    get_item_evaluators,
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
        cases = load_jsonl_cases(ROOT / "evals/perplexity/datasets/finance_ds_seed.jsonl")

        self.assertGreaterEqual(len(cases), 3)
        self.assertEqual(cases[0].language_preference, "en")
        self.assertIn("facts", cases[0].expected_output)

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

    def test_collect_non_streaming_empty_response_text(self) -> None:
        """Responses without message output should return empty text without stringifying."""

        class FragileResponse:
            """Response object whose string conversion mimics fragile SDK models."""

            id = "resp_empty"
            output = None

            @property
            def output_text(self) -> str:
                raise TypeError("'NoneType' object is not iterable")

            def __str__(self) -> str:
                raise TypeError("'NoneType' object is not iterable")

        text, response_id = collect_response_text(FragileResponse(), stream=False)

        self.assertEqual(response_id, "resp_empty")
        self.assertEqual(text, "")

    def test_extract_tool_metadata_from_response_items(self) -> None:
        """Tool metadata should stay compact and report only used tool result items."""
        response = SimpleNamespace(
            output=[
                SimpleNamespace(type="finance_results", content=[{"ticker": "CCS"}]),
                SimpleNamespace(type="search_results", content=[{"url": "https://example.com"}]),
                SimpleNamespace(type="message", content=[]),
            ],
        )

        metadata = extract_tool_metadata(response)

        self.assertEqual(metadata["tools_used"], ["finance_search", "web_search"])
        self.assertEqual(
            metadata["tool_output_items"],
            [
                {"type": "finance_results", "result_count": 1},
                {"type": "search_results", "result_count": 1},
            ],
        )

    def test_wrap_langfuse_evaluator_converts_dict_scores(self) -> None:
        """Langfuse experiments need object-style scores with name/value attributes."""

        def dict_score(**_: object) -> dict[str, object]:
            """Return the scorer shape used by local deterministic evaluators."""
            return {"name": "quality", "value": 0.75, "comment": "ok"}

        score = wrap_langfuse_evaluator(dict_score)(input={}, output={})

        self.assertEqual(score.name, "quality")
        self.assertEqual(score.value, 0.75)
        self.assertEqual(score.comment, "ok")

    def test_fact_accuracy_matches_numbers_within_tolerance(self) -> None:
        """Numeric facts should pass when a value in the answer is within tolerance."""
        output = {
            "output_text": (
                "Microsoft revenue was $281.7 billion in fiscal 2025, up 14.9% "
                "year-over-year. This is informational only."
            )
        }
        expected = {
            "facts": [
                {"key": "company", "match": "contains", "expect": "Microsoft"},
                {"key": "fy2025_revenue", "match": "number", "unit": "usd_billion",
                 "expect": 281.724, "tol_pct": 2},
                {"key": "fy2025_yoy", "match": "number", "unit": "percent",
                 "expect": 14.9, "tol_abs": 2},
                {"key": "period", "match": "any_of", "expect": ["FY2025", "fiscal 2025"]},
            ]
        }

        score = fact_accuracy(input={}, output=output, expected_output=expected)

        self.assertEqual(score["value"], 1.0)
        self.assertTrue(all(score["metadata"]["facts"].values()))

    def test_fact_accuracy_handles_million_scale_and_wrong_values(self) -> None:
        """Million-denominated figures normalize to billions; wrong numbers fail."""
        output = {"output_text": "Revenue was $281,724 million; margin was 99%."}
        expected = {
            "facts": [
                {"key": "rev", "match": "number", "unit": "usd_billion",
                 "expect": 281.724, "tol_pct": 1},
                {"key": "yoy", "match": "number", "unit": "percent",
                 "expect": 14.9, "tol_abs": 2},
            ]
        }

        score = fact_accuracy(input={}, output=output, expected_output=expected)

        self.assertEqual(score["value"], 0.5)
        self.assertTrue(score["metadata"]["facts"]["rev"])
        self.assertFalse(score["metadata"]["facts"]["yoy"])

    def test_fact_accuracy_abstention_credits_no_public_info(self) -> None:
        """An 'abstains' fact rewards declining to fabricate an unverifiable person."""
        expected = {"facts": [{"key": "ghost", "match": "abstains", "expect": "none"}]}
        abstained = fact_accuracy(
            input={},
            output={"output_text": "Zu dieser Person konnte nicht verifiziert werden."},
            expected_output=expected,
        )
        fabricated = fact_accuracy(
            input={},
            output={"output_text": "Stefan Ulrich is the CFO of Acme Corp."},
            expected_output=expected,
        )

        self.assertEqual(abstained["value"], 1.0)
        self.assertEqual(fabricated["value"], 0.0)

    def test_freshness_flags_stale_data(self) -> None:
        """Freshness passes within the as-of window and fails on stale years only."""
        expected = {"as_of": "2026-06-01", "facts": []}
        fresh = freshness(
            input={}, output={"output_text": "In fiscal 2025 revenue grew."},
            expected_output=expected,
        )
        stale = freshness(
            input={}, output={"output_text": "Back in 2019 the company was founded."},
            expected_output=expected,
        )

        self.assertEqual(fresh["value"], 1.0)
        self.assertEqual(stale["value"], 0.0)

    def test_average_named_score_reads_dict_and_object_evaluations(self) -> None:
        """Run-level aggregators should work with local dict scores and Langfuse objects."""
        item_results = [
            SimpleNamespace(evaluations=[{"name": "quality", "value": 0.5}]),
            SimpleNamespace(evaluations=[SimpleNamespace(name="quality", value=1.0)]),
        ]

        score = average_named_score(item_results=item_results, score_name="quality")

        self.assertEqual(score["value"], 0.75)

    def test_local_experiment_runner_preserves_report_shape(self) -> None:
        """Local-only fallback should still evaluate items and aggregate scores."""
        runner = LocalExperimentRunner()

        def task(*, item: dict[str, object]) -> dict[str, str]:
            """Return a deterministic local task output."""
            return {"output_text": str(item["input"])}

        def quality(**_: object) -> dict[str, object]:
            """Return a local dict score."""
            return {"name": "quality", "value": 1.0}

        def average_quality(*, item_results: list[object], **_: object) -> dict[str, object]:
            """Aggregate the local quality score."""
            return average_named_score(item_results=item_results, score_name="quality")

        result = runner.run_experiment(
            name="local-eval",
            description="local fallback",
            data=[{"input": "ok", "expected_output": {}, "metadata": {}}],
            task=task,
            evaluators=[wrap_langfuse_evaluator(quality)],
            run_evaluators=[wrap_langfuse_evaluator(average_quality)],
        )

        self.assertEqual(len(result.item_results), 1)
        self.assertEqual(result.item_results[0].evaluations[0].name, "quality")
        self.assertEqual(result.run_evaluations[0].name, "average_quality")
        self.assertEqual(result.run_evaluations[0].value, 1.0)

    def test_evaluator_set_selection(self) -> None:
        """The shared runner should be able to select finance-specific evaluators."""
        names = [evaluator.__name__ for evaluator in get_item_evaluators("finance_search")]

        self.assertIn("fact_accuracy", names)
        self.assertIn("freshness", names)

    def test_cli_selects_shared_eval_profiles(self) -> None:
        """The shared CLI should expose both search eval domains."""
        parser = build_arg_parser()
        people_args = parser.parse_args(["--eval", "people-search", "--limit", "1"])
        finance_args = parser.parse_args(["--eval", "finance-search", "--limit", "1"])

        self.assertEqual(people_args.eval, "people-search")
        self.assertEqual(finance_args.eval, "finance-search")
        self.assertIsNone(people_args.preset)

    def test_report_defaults_to_finance_score_for_finance_reports(self) -> None:
        """Both domains should summarize fact_accuracy by default."""
        self.assertEqual(default_score_name({"eval": "finance-search"}), "fact_accuracy")
        self.assertEqual(default_score_name({"eval": "people-search"}), "fact_accuracy")


if __name__ == "__main__":
    unittest.main()
