"""Render Langdock custom-action files for the async broker flow."""

from __future__ import annotations

import json
from pathlib import Path


START_RESEARCH_TEMPLATE = """\
const apiKey = data.auth.apiKey;
const content = data.input.content;
const preset = data.input.presetSelection || "deep-research";
const model = data.input.modelSelection;

if (!content || content.trim() === "") {
  throw new Error("No research prompt provided.");
}

const response = await ld.request({
  method: "POST",
  url: "BROKER_URL_VALUE/research",
  headers: {
    "Authorization": "Bearer " + apiKey,
    "Content-Type": "application/json",
  },
  body: {
    prompt: content.trim(),
    preset: preset,
    model: model && model.trim() !== "" ? model.trim() : null,
  },
});

if (response.status !== 200) {
  const errorBody = response.json || response.text || "No body returned";
  throw new Error("Broker error. Status: " + response.status + " - " + JSON.stringify(errorBody));
}

return response.json;
"""

GET_RESULT_TEMPLATE = """\
const apiKey = data.auth.apiKey;
const jobId = data.input.jobId;

if (!jobId || jobId.trim() === "") {
  throw new Error("No job ID provided.");
}

const response = await ld.request({
  method: "GET",
  url: "BROKER_URL_VALUE/research/" + jobId.trim(),
  headers: {
    "Authorization": "Bearer " + apiKey,
  },
});

if (response.status !== 200) {
  const errorBody = response.json || response.text || "No body returned";
  throw new Error("Broker error. Status: " + response.status + " - " + JSON.stringify(errorBody));
}

return response.json;
"""


def write_langdock_bundle(output_dir: Path, *, broker_url: str) -> list[Path]:
    """Write a two-action Langdock bundle for starting and polling research jobs."""
    output_dir.mkdir(parents=True, exist_ok=True)
    files = {
        output_dir / "start_research_action.js": _bake_url(START_RESEARCH_TEMPLATE, broker_url),
        output_dir / "get_result_action.js": _bake_url(GET_RESULT_TEMPLATE, broker_url),
        output_dir / "start-research-config.json": json.dumps(
            build_start_action_payload(broker_url=broker_url), indent=2
        ),
        output_dir / "get-result-config.json": json.dumps(
            build_get_result_payload(broker_url=broker_url), indent=2
        ),
        output_dir / "README.md": build_setup_markdown(),
    }
    for path, content in files.items():
        path.write_text(content, encoding="utf-8")
    return list(files.keys())


def build_start_action_payload(*, broker_url: str) -> dict[str, object]:
    """Return Langdock metadata for the start action."""
    return {
        "name": "Start Deep Research",
        "description": "Submit a long-running research job and return a job ID.",
        "code": _bake_url(START_RESEARCH_TEMPLATE, broker_url),
        "inputFields": [
            {
                "key": "content",
                "label": "Content",
                "type": "MULTI_LINE_TEXT",
                "description": "Research question or task.",
                "required": True,
            },
            {
                "key": "presetSelection",
                "label": "Preset",
                "type": "SELECT",
                "description": "Research preset.",
                "required": True,
                "options": ["deep-research", "advanced-deep-research"],
            },
            {
                "key": "modelSelection",
                "label": "Model Override",
                "type": "TEXT",
                "description": "Optional model override.",
                "required": False,
            },
        ],
    }


def build_get_result_payload(*, broker_url: str) -> dict[str, object]:
    """Return Langdock metadata for the polling action."""
    return {
        "name": "Get Research Result",
        "description": "Poll a previously submitted research job.",
        "code": _bake_url(GET_RESULT_TEMPLATE, broker_url),
        "inputFields": [
            {
                "key": "jobId",
                "label": "Job ID",
                "type": "TEXT",
                "description": "The job ID returned by Start Deep Research.",
                "required": True,
            },
        ],
    }


def build_setup_markdown() -> str:
    """Return setup notes for a generated Langdock bundle."""
    return """# Langdock Async Research Setup

This bundle creates a two-step flow:

1. `Start Deep Research` submits a job to the broker and returns a `job_id`.
2. `Get Research Result` polls the broker with that `job_id`.

Configure the Langdock integration with API key authentication. The API key must match the broker's `BROKER_API_KEY` environment variable.
"""


def _bake_url(template: str, broker_url: str) -> str:
    return template.replace("BROKER_URL_VALUE", broker_url.rstrip("/"))

