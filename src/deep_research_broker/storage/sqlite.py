"""SQLite-backed job storage for the async broker."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import aiosqlite

from deep_research_broker.domain.jobs import JobStatus, ResearchJob, utc_now_iso

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id          TEXT PRIMARY KEY,
    status      TEXT NOT NULL DEFAULT 'pending',
    prompt      TEXT NOT NULL,
    preset      TEXT NOT NULL,
    model       TEXT,
    max_steps   INTEGER,
    result_json TEXT,
    error       TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
"""


class JobStore:
    """Small SQLite repository for research jobs."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db: aiosqlite.Connection | None = None

    async def init(self) -> None:
        """Open the database and create missing tables."""
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self._db_path)
        self._db.row_factory = aiosqlite.Row
        await self._db.executescript(_SCHEMA)
        await self._db.commit()

    async def close(self) -> None:
        """Close the database connection if it is open."""
        if self._db is not None:
            await self._db.close()
            self._db = None

    async def create_job(
        self,
        *,
        prompt: str,
        preset: str,
        model: str | None = None,
        max_steps: int | None = None,
    ) -> str:
        """Create a pending job and return its public ID."""
        job_id = uuid.uuid4().hex[:12]
        now = utc_now_iso()
        db = self._require_db()
        await db.execute(
            "INSERT INTO jobs (id, status, prompt, preset, model, max_steps, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (job_id, JobStatus.PENDING.value, prompt, preset, model, max_steps, now, now),
        )
        await db.commit()
        return job_id

    async def set_running(self, job_id: str) -> None:
        """Mark a job as currently being executed."""
        await self._set_status(job_id, JobStatus.RUNNING)

    async def set_completed(self, job_id: str, result: dict[str, Any]) -> None:
        """Store a completed normalized result."""
        db = self._require_db()
        await db.execute(
            "UPDATE jobs SET status = ?, result_json = ?, error = NULL, updated_at = ? WHERE id = ?",
            (JobStatus.COMPLETED.value, json.dumps(result, default=str), utc_now_iso(), job_id),
        )
        await db.commit()

    async def set_failed(self, job_id: str, error: str) -> None:
        """Store a failed job state."""
        db = self._require_db()
        await db.execute(
            "UPDATE jobs SET status = ?, error = ?, updated_at = ? WHERE id = ?",
            (JobStatus.FAILED.value, error, utc_now_iso(), job_id),
        )
        await db.commit()

    async def get_job(self, job_id: str) -> ResearchJob | None:
        """Return a job by ID, or None when not found."""
        db = self._require_db()
        cursor = await db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,))
        row = await cursor.fetchone()
        return _row_to_job(row) if row else None

    async def get_pending_jobs(self) -> list[ResearchJob]:
        """Return pending jobs ordered by creation time."""
        db = self._require_db()
        cursor = await db.execute(
            "SELECT * FROM jobs WHERE status = ? ORDER BY created_at",
            (JobStatus.PENDING.value,),
        )
        rows = await cursor.fetchall()
        return [_row_to_job(row) for row in rows]

    async def _set_status(self, job_id: str, status: JobStatus) -> None:
        db = self._require_db()
        await db.execute(
            "UPDATE jobs SET status = ?, updated_at = ? WHERE id = ?",
            (status.value, utc_now_iso(), job_id),
        )
        await db.commit()

    def _require_db(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError("JobStore has not been initialized")
        return self._db


def _row_to_job(row: aiosqlite.Row) -> ResearchJob:
    result_json = row["result_json"]
    return ResearchJob(
        id=row["id"],
        status=JobStatus(row["status"]),
        prompt=row["prompt"],
        preset=row["preset"],
        model=row["model"],
        max_steps=row["max_steps"],
        result=json.loads(result_json) if result_json else None,
        error=row["error"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )

