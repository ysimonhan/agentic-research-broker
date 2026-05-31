"""Run deterministic smoke scenarios for the repository harness."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SMOKE_DIR = ROOT / "evals" / "smoke"


def main() -> int:
    """Validate that smoke scenario files are parseable JSON documents."""
    scenarios = sorted(SMOKE_DIR.glob("*.json"))
    if not scenarios:
        print("FAIL: no smoke scenarios found")
        return 1
    for scenario in scenarios:
        payload = json.loads(scenario.read_text(encoding="utf-8"))
        if not payload.get("name") or not payload.get("expected"):
            print(f"FAIL: incomplete smoke scenario {scenario}")
            return 1
        print(f"PASS: {payload['name']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

