# Railway Deployment

## What Gets Deployed

Railway deploys the broker process, not every package as an independent service. The runtime entrypoint is:

```powershell
uv run uvicorn r_broker.api.main:app --host 0.0.0.0 --port ${PORT:-8000}
```

That command is defined in `railway.toml`, and the Docker fallback uses the same `r_broker.api.main:app` ASGI target. `r_integrations` and `r_evals` are included in the repository and installable package, but they do not run as services on Railway unless you explicitly change the start command.

## Environment Variables

Set these in Railway:

```text
BROKER_API_KEY=replace-with-random-bearer-token
PERPLEXITY_API_KEY=replace-with-provider-key
DATA_DIR=/data
ARTIFACTS_DIR=/data/artifacts
```

`PLEX_SANDBOX` is for local or controlled eval runs and should not be needed by the broker deployment.

## Deploy Flow

1. Create a Railway project from this repository.
2. Keep the root directory as the project root.
3. Let Railway use `railway.toml`, or set the start command manually to the `uvicorn r_broker.api.main:app` command above.
4. Configure the environment variables.
5. Add persistent storage if you want SQLite state and generated reports to survive restarts, then point `DATA_DIR` and `ARTIFACTS_DIR` at that mounted path.
6. Use the deployed Railway URL as the `brokerUrl` in Langdock custom actions.

## Why This Deploys Only `r_broker`

Python packages are importable code; deployment is controlled by the process entrypoint. Since the Railway start command launches `r_broker.api.main:app`, the running web service is only the broker API. The integration and eval packages remain supporting code for generating Langdock artifacts and running offline/provider evals.
