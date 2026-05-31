from pathlib import Path


def test_public_repo_scaffold_has_core_docs() -> None:
    root = Path(__file__).resolve().parents[1]

    assert (root / "README.md").exists()
    assert (root / "AGENTS.md").exists()
    assert (root / ".env.example").exists()
    assert (root / "docs" / "privacy.md").exists()
