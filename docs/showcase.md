# FDE Portfolio Showcase

## System Story

`agentic-research-broker` demonstrates an enterprise research workflow that crosses the boundaries a forward deployed engineer normally has to own:

1. A deployed API broker accepts research requests, starts async jobs, stores state, and exposes polling endpoints.
2. Langdock custom actions turn those endpoints into enterprise-user workflows.
3. Perplexity evals test new Agent API capabilities before they are promoted into broker features or Langdock actions.

The project is intentionally split by responsibility rather than by vendor name. Vendor-specific code lives one layer down from the system boundary.

## Package Boundaries

`src/r_broker` is the Railway-deployable runtime. It owns FastAPI routes, job state, provider adapters, workers, and report generation.

`src/r_integrations` is the enterprise integration layer. It owns Langdock action bundle rendering and is the home for future package-backed custom actions.

`src/r_evals` is the experimentation layer. It owns eval runners, profiles, scorers, and report summarization for provider feature tests.

`evals/perplexity` stores eval data and configuration. Code stays in `src`; datasets, model configs, and generated reports stay in `evals`.

## Promotion Path

New Perplexity capabilities should enter through `r_evals` first. Once a capability is useful and safely scored against synthetic data, it can be promoted in one of two ways:

1. Add broker support in `r_broker` when the capability should become part of the async managed research flow.
2. Add a Langdock action under `r_integrations` when the capability should be exposed directly as an enterprise assistant tool.

This keeps experiments from leaking into production paths while still making the path from prototype to deployment explicit.
