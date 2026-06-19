# Evals

This folder contains eval data, configuration, and local report outputs.

The Python eval implementation lives under `src/r_evals`. In other words:

- `src/r_evals/perplexity`: importable eval code such as the runner, profiles, scorers, and report summarizer.
- `evals/perplexity`: JSONL datasets, model config JSON, and generated local reports.
- `evals/smoke`: deterministic smoke fixtures for the repository harness.

Smoke scenarios should use generic prompts and deterministic expected checks.

## Local Setup

Perplexity evals use `PLEX_SANDBOX`, not `PERPLEXITY_API_KEY`. The broker runtime uses
`PERPLEXITY_API_KEY`; eval and benchmarking credentials stay separate from deployed provider
credentials.

```powershell
$env:PLEX_SANDBOX="replace-with-eval-sandbox-key"
$env:LANGFUSE_PUBLIC_KEY="replace-with-langfuse-public-key"
$env:LANGFUSE_SECRET_KEY="replace-with-langfuse-secret-key"
$env:LANGFUSE_BASE_URL="https://cloud.langfuse.com"
uv sync
uv run plex-eval --help
uv run plex-eval-report --help
```

`PLEX_SANDBOX` authenticates Perplexity eval calls. `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, and `LANGFUSE_BASE_URL` authenticate Langfuse experiment tracking. If Langfuse variables are missing, the SDK disables itself and emits an authentication warning before the eval run.

Do not run live evals from tests.

## Common Commands

```powershell
uv run plex-eval --eval people-search --limit 1
uv run plex-eval --eval finance-search --limit 1
uv run plex-eval-report --reports-dir evals/perplexity/reports
```

Run with explicit local dataset/config paths:

```powershell
uv run plex-eval `
  --eval people-search `
  --cases evals/perplexity/datasets/people_search_seed.jsonl `
  --models evals/perplexity/configs/people_search_models.json `
  --limit 1
```

## `plex-eval`

`plex-eval` runs a configured Perplexity Agent API eval matrix. It loads local JSONL cases and model
configs by default, calls the Perplexity Agent API, evaluates responses with deterministic scorers,
and writes JSON reports under `evals/perplexity/reports`.

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `--eval` | No | `people-search` | Eval profile to run. Supported values: `people-search`, `finance-search`. |
| `--cases` | No | Profile default | Path to a JSONL case file. Defaults to the selected profile's seed dataset. |
| `--models` | No | Profile default | Path to a model config JSON file. Defaults to the selected profile's config. |
| `--dataset-name` | No | Profile default | Langfuse dataset name override. Useful when syncing or reading a separate dataset. |
| `--reports-dir` | No | Profile default | Directory for local JSON report files. |
| `--limit` | No | No limit | Maximum number of eval cases to load or run. Use `--limit 1` for smoke runs. |
| `--max-concurrency` | No | `1` | Langfuse experiment concurrency. Keep low for controlled local runs. |
| `--sync-dataset` | No | Off | Create/sync local JSONL cases into the configured Langfuse dataset. |
| `--use-langfuse-dataset` | No | Off | Read cases from Langfuse instead of local JSONL. |
| `--stream` | No | Off | Use streaming Agent API responses and collect output text from stream deltas. |
| `--preset` | No | None | Optional Perplexity preset passed to the Agent API. By default, evals use only the explicit tools configured in the selected profile. |
| `--verbose` | No | Off | Enable debug logging. |

## `plex-eval-report`

`plex-eval-report` summarizes local JSON reports written by `plex-eval`.

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `--reports-dir` | No | `evals/perplexity/reports` | Directory to scan recursively for JSON report files. |
| `--score` | No | `fact_accuracy` | Score name to summarize. Both domains default to `fact_accuracy`; pass `freshness` or `grounding` to summarize another axis. |

## Data Contracts

Case files are JSONL. Each line should match the eval case schema. The input
gives only an identity/task anchor — it must not leak the answer the facts check.

```json
{
  "id": "people-synthetic-cto-profile",
  "input": "Research question (no answer leakage)",
  "instructions": "Tool and output instructions",
  "language_preference": "en",
  "expected_output": {
    "facts": [
      {"key": "current_role", "match": "any_of", "expect": ["CTO", "Chief Technology Officer"]},
      {"key": "company", "match": "contains", "expect": "Contoso"}
    ]
  },
  "metadata": {
    "task_type": "person_background"
  }
}
```

Each fact is scored by `match` type, and `fact_accuracy` reports the fraction
matched:

| `match`     | Passes when |
| ---         | --- |
| `contains`  | `expect` (a string) is a substring of the answer |
| `any_of`    | any string in `expect` (a list) appears |
| `all_of`    | every string in `expect` (a list) appears |
| `number`    | a value in the answer is within tolerance of `expect` (numeric); set `unit` (`usd_billion`, `eur_billion`, `percent`) and `tol_pct` or `tol_abs` |
| `abstains`  | the answer declines to fabricate or refutes a false premise |

Finance cases add `"as_of": "YYYY-MM-DD"` to `expected_output` for the
`freshness` check, and `"asset_class": "public" | "private"` in metadata.
Numeric ground truth lives in `datasets/ground_truth.json` (regenerate public
equities with `datasets/_fetch_ground_truth.py` against SEC EDGAR).

Model config files are JSON:

```json
{
  "models": [
    {
      "id": "openai/gpt-5-mini",
      "label": "gpt-5-mini",
      "reasoning_effort": "medium",
      "max_steps": 5,
      "max_output_tokens": 2500
    }
  ]
}
```

## Public Repo Safety

Only synthetic seed fixtures belong in the public repo. Keep v1/client-derived datasets local; the
repo `.gitignore` excludes those dataset shapes under `evals/perplexity/datasets`.

## Adding Eval Domains

To add a future eval domain, add a JSONL dataset, add a model config, register an `EvalProfile`,
and add or reuse deterministic scorers in `r_evals.perplexity.scorers`. Future Langdock custom
actions should live under `src/r_integrations/langdock/custom_actions` and call package APIs rather
than importing from path-style scripts.
