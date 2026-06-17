# Evals

Smoke scenarios live under `evals/smoke`. They should use generic prompts and deterministic expected checks.

Perplexity integration eval datasets and model configs live under `evals/datasets` and `evals/configs`.
The importable eval harness lives in `src/plex_integration/evals` and is exposed through:

```powershell
uv run plex-eval --eval people-search --limit 1
uv run plex-eval --eval finance-search --limit 1
uv run plex-eval-report --reports-dir evals/reports
```

The broker runtime uses `PERPLEXITY_API_KEY`; these evals intentionally use `PLEX_SANDBOX`
so test and benchmarking credentials stay separate from deployed provider credentials. Do not run
live evals from tests.

To add a future eval domain, add a JSONL dataset, add a model config, register an `EvalProfile`,
and add or reuse deterministic scorers in `plex_integration.evals.scorers`. Future Langdock custom
actions should live under `src/plex_integration/langdock/custom_actions` and call package APIs rather
than importing from path-style scripts.
