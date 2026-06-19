# Langdock Async Research Actions

A two-step Langdock custom-action flow for the research broker:

1. `Start Deep Research` (`start_research_action.js`) submits a job to the broker and returns a `job_id`.
2. `Get Research Result` (`get_result_action.js`) polls the broker with that `job_id`.

Each action has a matching `*-config.json` describing its name, description, and input fields.

## Setup

1. Open each `*_action.js` file and replace the `BROKER_URL_VALUE` placeholder with your deployed broker URL (no trailing slash), e.g. `https://your-broker.up.railway.app`.
2. Paste the action code into Langdock, using the matching `*-config.json` for the action name, description, and input fields.
3. Configure the Langdock integration with API key authentication. The API key must match the broker's `BROKER_API_KEY` environment variable.
