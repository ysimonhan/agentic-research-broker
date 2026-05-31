"""Runtime configuration for the research broker."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-backed settings for local and Railway deployments."""

    broker_api_key: str = ""
    perplexity_api_key: str = ""
    perplexity_base_url: str = "https://api.perplexity.ai"
    data_dir: Path = Path("data")
    artifacts_dir: Path = Path("artifacts")
    worker_enabled: bool = True

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def database_path(self) -> Path:
        """Return the SQLite database path for broker job state."""
        return self.data_dir / "jobs.db"

