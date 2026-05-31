# Architecture

The broker separates long-running research into explicit workflow states:

```text
submitted -> running -> completed
                    \-> failed
```

The key boundary is between request submission and provider execution. API callers receive a `job_id` quickly, while a background worker handles the slow provider call and stores the normalized result.

## Components

- `api`: validates requests, enforces bearer-token auth, and exposes job state.
- `storage`: persists job state in SQLite for a small deployed prototype.
- `services.provider`: isolates live provider HTTP calls from domain logic.
- `services.worker`: runs pending jobs and records completed or failed states.
- `services.reports`: turns completed results into DOCX and PDF artifacts.
- `services.langdock`: renders a two-action integration bundle for start and polling flows.

## Decision

This repo keeps a simple single-process worker and SQLite store because the public portfolio target is an inspectable deployed prototype. A production system would move long-running execution into a durable queue with idempotent workers and stronger retry semantics.
