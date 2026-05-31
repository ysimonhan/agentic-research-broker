# AGENTS.md

## Purpose
This repository is a sanitized public portfolio case study for an async AI research broker.

## Rules
- Do not add client names, private prompts, internal URLs, generated research outputs, or credentials.
- Use synthetic or generic research prompts only.
- Keep provider calls behind explicit service boundaries.
- Treat generated research as advisory output that needs human review.
- Preserve clear boundaries between API, domain logic, services, storage, and reporting.
- Run `uv run pytest`, `uv run ruff check .`, and `uv run python scripts/check_repo.py` before publishing changes.

