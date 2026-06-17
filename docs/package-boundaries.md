# Package Boundaries

## `r_broker`

The broker package is the deployed runtime. It owns HTTP routes, job state, provider calls, background processing, and generated research reports. It should not know about eval datasets or Langdock-specific action file formats.

## `r_integrations`

The integration package owns enterprise-facing adapters. Today that means Langdock action bundle rendering and placeholders for future custom actions. Direct Langdock actions and broker-mediated Langdock actions should share contracts here instead of duplicating request logic across scripts.

There is no active `src/plex_integration` package in the restructured project. Its former responsibilities were split into `r_integrations` for enterprise integration adapters and `r_evals` for provider evaluation harnesses.

## `r_evals`

The eval package owns provider experimentation. Perplexity people-search and finance-search evals live under `r_evals.perplexity`, use `PLEX_SANDBOX`, and should remain offline in tests. A capability graduates from evals only after its data shape, scoring behavior, and integration contract are clear.

## Data Locations

Runtime state belongs under the broker's configured data and artifact directories. Eval datasets, model configs, and reports belong under `evals/perplexity`. Smoke checks for the public repo harness remain under `evals/smoke`.
