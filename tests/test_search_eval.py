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
        cases = load_jsonl_cases(ROOT / "evals/perplexity/datasets/finance_ds_seed.jsonl")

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

        self.assertIn("finance_quality", names)
        self.assertIn("required_metric_coverage", names)

    def test_cli_selects_shared_eval_profiles(self) -> None:
        """The shared CLI should expose both search eval domains."""
        parser = build_arg_parser()
        people_args = parser.parse_args(["--eval", "people-search", "--limit", "1"])
        finance_args = parser.parse_args(["--eval", "finance-search", "--limit", "1"])

        self.assertEqual(people_args.eval, "people-search")
        self.assertEqual(finance_args.eval, "finance-search")
        self.assertIsNone(people_args.preset)

    def test_report_defaults_to_finance_score_for_finance_reports(self) -> None:
        """Finance reports should summarize finance_quality by default."""
        self.assertEqual(default_score_name({"eval": "finance-search"}), "finance_quality")
        self.assertEqual(default_score_name({"eval": "people-search"}), "heuristic_quality")


if __name__ == "__main__":
    unittest.main()
