"""Lightweight repository contract checks for the public portfolio repo."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_PATHS = [
    "AGENTS.md",
    "README.md",
    ".env.example",
    "pyproject.toml",
    "docs/index.md",
    "docs/privacy.md",
    "evals/smoke",
    "src/deep_research_broker",
    "tests",
]
FORBIDDEN_PATHS = [
    ".env",
    ".git_repo_backup",
    "artifacts/langdock",
]
FORBIDDEN_TEXT = [
    "und" + "consorten",
    "/" + "C:/",
    "Master" + ".dotx",
]


def main() -> int:
    """Run repository contract checks and return a process exit code."""
    failures: list[str] = []
    for path in REQUIRED_PATHS:
        if not (ROOT / path).exists():
            failures.append(f"Missing required path: {path}")
    for path in FORBIDDEN_PATHS:
        if (ROOT / path).exists():
            failures.append(f"Forbidden path exists: {path}")
    for file_path in ROOT.rglob("*"):
        if not file_path.is_file() or ".git" in file_path.parts:
            continue
        if any(
            part in {".git", ".venv", ".uv-cache", "__pycache__"}
            or part.endswith(".egg-info")
            for part in file_path.parts
        ):
            continue
        if file_path.suffix.lower() not in {".md", ".py", ".toml", ".json", ".example", ""}:
            continue
        text = file_path.read_text(encoding="utf-8", errors="ignore")
        for token in FORBIDDEN_TEXT:
            if token.lower() in text.lower():
                failures.append(f"Forbidden text {token!r} found in {file_path.relative_to(ROOT)}")
    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        return 1
    print("Repository contract checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
