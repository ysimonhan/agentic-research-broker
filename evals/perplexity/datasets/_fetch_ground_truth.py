# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Pull authoritative annual figures from SEC EDGAR XBRL for eval ground truth.

Run: python evals/perplexity/datasets/_fetch_ground_truth.py
Source of truth for completed fiscal years; carries provenance (accession no.).
"""

from __future__ import annotations

import datetime
import json
import urllib.request

HEADERS = {"User-Agent": "agentic-research-broker eval (simon.han@undconsorten.de)"}
CIKS = {"MSFT": "0000789019", "AAPL": "0000320193", "NVDA": "0001045810"}
CONCEPTS = ["RevenueFromContractWithCustomerExcludingAssessedTax", "NetIncomeLoss"]


def fetch(cik: str, concept: str) -> dict:
    url = f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/us-gaap/{concept}.json"
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def annual_rows(payload: dict) -> list[tuple[str, int | None, float]]:
    seen: set[tuple[str, float]] = set()
    rows: list[tuple[str, int | None, float]] = []
    for unit in payload.get("units", {}).get("USD", []):
        if not str(unit.get("form", "")).startswith("10-K"):
            continue
        start, end = unit.get("start"), unit.get("end")
        if not start or not end:
            continue
        duration = (datetime.date.fromisoformat(end) - datetime.date.fromisoformat(start)).days
        if not 350 <= duration <= 380:  # full fiscal year only
            continue
        key = (end, float(unit["val"]))
        if key in seen:
            continue
        seen.add(key)
        rows.append((end, unit.get("fy"), float(unit["val"])))
    return sorted(rows)


def main() -> None:
    for ticker, cik in CIKS.items():
        for concept in CONCEPTS:
            try:
                rows = annual_rows(fetch(cik, concept))
            except Exception as exc:  # noqa: BLE001
                print(f"== {ticker} {concept} == ERROR {exc}")
                continue
            print(f"== {ticker} {concept} ==")
            for end, fy, val in rows:
                print(f"  end={end} fy={fy} val={val/1e9:,.3f}B")


if __name__ == "__main__":
    main()
