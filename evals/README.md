# Evals

Smoke scenarios live under `evals/smoke`. They should use generic prompts and deterministic expected checks.

Perplexity integration eval datasets and model configs live under `evals/perplexity/datasets`
and `evals/perplexity/configs`. The importable eval harness lives in
`src/r_evals/perplexity` and is exposed through:

```powershell
uv run plex-eval --eval people-search --limit 1
uv run plex-eval --eval finance-search --limit 1
uv run plex-eval-report --reports-dir evals/perplexity/reports
```

The broker runtime uses `PERPLEXITY_API_KEY`; these evals intentionally use `PLEX_SANDBOX`
so test and benchmarking credentials stay separate from deployed provider credentials. Do not run
live evals from tests.

Only synthetic seed fixtures belong in the public repo. Keep v1/client-derived datasets local; the
repo `.gitignore` excludes those dataset shapes under `evals/perplexity/datasets`.

To add a future eval domain, add a JSONL dataset, add a model config, register an `EvalProfile`,
and add or reuse deterministic scorers in `r_evals.perplexity.scorers`. Future Langdock custom
actions should live under `src/r_integrations/langdock/custom_actions` and call package APIs rather
than importing from path-style scripts.
