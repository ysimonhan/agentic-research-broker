# Agentic Research Broker

`agentic-research-broker` is a sanitized portfolio case study for enterprise AI research workflows. It combines a Railway-deployable async broker, Langdock custom-action integrations, and a Perplexity eval pipeline for testing new provider capabilities before they become user-facing workflows.

This is the clean public edition of a deeper research workflow prototype. It does not preserve fork history, generated artifacts, client prompts, or internal deployment state.

## Why This Exists

Forward deployed AI work often fails at the workflow boundary: a model call takes longer than a chat action, browser request, or business user can reasonably wait. The engineering problem is not just calling a provider. It is making the workflow observable, retryable, authenticated, and easy to integrate into tools such as Langdock or custom internal assistants.

This project demonstrates three FDE-relevant systems working together:

- `r_broker`: async job orchestration for long-running research requests
- `r_integrations`: Langdock custom-action rendering and future action adapters
- `r_evals`: Perplexity Agent API evals for people-search and finance-search experiments

## Architecture

```text
API client or Langdock action
  -> FastAPI broker (`r_broker`)
  -> SQLite job store
  -> background worker
  -> research provider client
  -> normalized result
  -> DOCX/PDF report artifact

Perplexity evals sit beside that runtime flow. They use `PLEX_SANDBOX`, synthetic datasets, and deterministic scorers so provider experiments remain separate from the deployed broker's `PERPLEXITY_API_KEY`.
```

The broker returns a `job_id` immediately. Callers poll for status and retrieve the normalized answer, citations, usage metadata, and optional generated report files when complete.

## Quick Start

```powershell
uv sync
uv run uvicorn r_broker.api.main:app --reload --port 8000
```

Run tests and checks:

```powershell
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run python scripts/check_repo.py
uv run python scripts/run_harness.py
```

## CLI

Render a Langdock action bundle for a deployed broker:

```powershell
uv run python main.py render-langdock --broker-url "https://your-broker.up.railway.app"
```

An example standalone Langdock custom action lives at
`src/r_integrations/langdock/custom_actions/start_research_example.js`.

## API

- `GET /health`
- `POST /research`
- `GET /research/{job_id}`

Protected endpoints require:

```text
Authorization: Bearer <BROKER_API_KEY>
```

## Repository Shape

```text
src/r_broker/
  api/       FastAPI schemas and route handlers
  domain/    normalized research and job models
  services/  provider adapter, worker, and report generation
  storage/   SQLite job repository

src/r_integrations/
  langdock/  custom-action bundle rendering and future action adapters

src/r_evals/
  perplexity/ Perplexity Agent API eval runner, profiles, scorers, and report CLI

evals/perplexity/
  datasets/  synthetic JSONL eval cases
  configs/   model comparison configs

tests/       focused tests for API, normalization, worker, reports, and integrations
docs/        architecture, privacy, and quality notes
evals/smoke/ smoke scenarios for the repo harness
```

## Deployment

The repo includes Railway-ready deployment files:

- [Dockerfile](Dockerfile)
- [railway.toml](railway.toml)

Set `BROKER_API_KEY`, `PERPLEXITY_API_KEY`, and `DATA_DIR` in Railway. For a real deployment, mount durable storage and point `DATA_DIR` at that volume.

Railway deploys only the broker process because `railway.toml` starts
`uvicorn r_broker.api.main:app`. The `r_integrations` and `r_evals` packages are supporting
library code; they do not run as separate Railway services unless you create separate services or
change the start command. See [docs/railway-deployment.md](docs/railway-deployment.md).

## Privacy And Safety

- Public examples must use synthetic or generic prompts.
- API keys are loaded from environment variables.
- Generated artifacts are ignored by Git.
- Results are treated as draft research output, not final decisions.
- Real deployments would need access control, durable storage, audit logging, rate limits, and retention policies.

## Limitations

- SQLite is suitable for a small prototype, not high-concurrency production use.
- The default worker is intentionally simple and single-process.
- Provider API behavior should be regression-tested when upstream schemas change.
- The public repo excludes internal prompts, generated outputs, and organization-specific action bundles.
