"""Command-line utilities for the public broker repo."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from deep_research_broker.services.langdock import write_langdock_bundle


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser."""
    parser = argparse.ArgumentParser(description="Deep research broker utilities")
    subparsers = parser.add_subparsers(dest="command", required=True)

    langdock_parser = subparsers.add_parser("render-langdock", help="Write Langdock action files")
    langdock_parser.add_argument("--out-dir", default="artifacts/langdock")
    langdock_parser.add_argument("--broker-url", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "render-langdock":
        files = write_langdock_bundle(Path(args.out_dir), broker_url=args.broker_url)
        print(json.dumps({"files": [str(path) for path in files]}, indent=2))
        return 0
    parser.error(f"Unsupported command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

