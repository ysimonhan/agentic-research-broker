# Deep Research Broker

`deep-research-broker` is a sanitized portfolio case study for long-running AI research workflows. It exposes a small FastAPI broker that accepts a research request, starts an async provider job, stores state, and lets a caller poll for completion instead of holding one long request open.

This is the clean public edition of a deeper research workflow prototype. It does not preserve fork history, generated artifacts, client prompts, or internal deployment state.

## Why This Exists

Forward deployed AI work often fails at the workflow boundary: a model call takes longer than a chat action, browser request, or business user can reasonably wait. The engineering problem is not just calling a provider. It is making the workflow observable, retryable, authenticated, and easy to integrate into tools such as Langdock or custom internal assistants.

This project demonstrates:

- async job orchestration for long-running AI tasks
- bearer-token protected FastAPI endpoints
- SQLite-backed job state for a small deployed prototype
- provider response normalization
- report generation for completed research
- Langdock custom-action rendering for start and polling flows
- Railway-ready deployment files
- tests and repo checks around the core workflow

## Architecture

```text
API client or Langdock action
  -> FastAPI broker
  -> SQLite job store
  -> background worker
  -> research provider client
  -> normalized result
  -> DOCX/PDF report artifact
```

The broker returns a `job_id` immediately. Callers poll for status and retrieve the normalized answer, citations, usage metadata, and optional generated report files when complete.

## Quick Start

```powershell
uv sync
uv run uvicorn deep_research_broker.api.main:app --reload --port 8000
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
src/deep_research_broker/
  api/       FastAPI schemas and route handlers
  domain/    normalized research and job models
  services/  provider adapter, worker, reports, Langdock rendering
  storage/   SQLite job repository

tests/       focused tests for API, normalization, worker, reports, and integrations
docs/        architecture, privacy, and quality notes
evals/       smoke scenarios for the repo harness
src/plex_integration/
  evals/     Perplexity Agent API eval runner, profiles, scorers, and report summary CLI
  langdock/  placeholders for future package-backed Langdock custom actions
```

## Deployment

The repo includes Railway-ready deployment files:

- [Dockerfile](Dockerfile)
- [railway.toml](railway.toml)

Set `BROKER_API_KEY`, `PERPLEXITY_API_KEY`, and `DATA_DIR` in Railway. For a real deployment, mount durable storage and point `DATA_DIR` at that volume.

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
