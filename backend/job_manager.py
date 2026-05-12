"""
Job Manager — SQLite-backed store for prediction jobs with async log streaming.
Jobs persist across server restarts. DB file: TEMP_DIR/jobs.db
"""

import asyncio
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncGenerator, Optional


class JobStatus:
    QUEUED = "queued"
    DOWNLOADING = "downloading"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


_DB_PATH = str(Path(os.getenv("TEMP_DIR",
    str(Path(__file__).parent.parent / "data"))) / "jobs.db")


def _get_conn() -> sqlite3.Connection:
    Path(_DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(_DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            job_id      TEXT PRIMARY KEY,
            gcs_path    TEXT,
            status      TEXT,
            created_at  TEXT,
            updated_at  TEXT,
            logs        TEXT DEFAULT '[]',
            annotations TEXT DEFAULT NULL,
            annotation_file TEXT DEFAULT NULL,
            wav_file    TEXT DEFAULT NULL,
            detection_count INTEGER DEFAULT 0,
            error       TEXT DEFAULT NULL
        )
    """)
    conn.commit()
    return conn


def _row_to_dict(row) -> dict:
    d = dict(row)
    if d.get("annotations") and isinstance(d["annotations"], str):
        try:
            d["annotations"] = json.loads(d["annotations"])
        except Exception:
            d["annotations"] = []
    if d.get("logs") and isinstance(d["logs"], str):
        try:
            d["logs"] = json.loads(d["logs"])
        except Exception:
            d["logs"] = []
    return d


class JobManager:
    def __init__(self):
        self._conn = _get_conn()
        self._log_queues: dict[str, asyncio.Queue] = {}

    # ── CRUD ──────────────────────────────────────────────────────────────────

    def create(self, job_id: str, gcs_path: str) -> dict:
        now = _now()
        self._conn.execute("""
            INSERT INTO jobs (job_id, gcs_path, status, created_at, updated_at, logs)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (job_id, gcs_path, JobStatus.QUEUED, now, now, "[]"))
        self._conn.commit()
        self._log_queues[job_id] = asyncio.Queue()
        return self.get(job_id)

    def get(self, job_id: str) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM jobs WHERE job_id = ?", (job_id,)
        ).fetchone()
        return _row_to_dict(row) if row else None

    def list_all(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC"
        ).fetchall()
        return [_row_to_dict(r) for r in rows]

    # ── Status & logging ──────────────────────────────────────────────────────

    def set_status(self, job_id: str, status: str):
        self._conn.execute(
            "UPDATE jobs SET status = ?, updated_at = ? WHERE job_id = ?",
            (status, _now(), job_id)
        )
        self._conn.commit()

    def log(self, job_id: str, line: str):
        ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
        entry = f"[{ts}] {line}"
        # Append to JSON log array in DB
        row = self._conn.execute(
            "SELECT logs FROM jobs WHERE job_id = ?", (job_id,)
        ).fetchone()
        if not row:
            return
        try:
            logs = json.loads(row["logs"] or "[]")
        except Exception:
            logs = []
        logs.append(entry)
        # Keep last 500 log lines to avoid unbounded growth
        if len(logs) > 500:
            logs = logs[-500:]
        self._conn.execute(
            "UPDATE jobs SET logs = ?, updated_at = ? WHERE job_id = ?",
            (json.dumps(logs), _now(), job_id)
        )
        self._conn.commit()
        if job_id in self._log_queues:
            try:
                self._log_queues[job_id].put_nowait(entry)
            except asyncio.QueueFull:
                pass

    def finish(self, job_id: str, annotations: list,
               annotation_file: str, wav_file: str = ""):
        self._conn.execute("""
            UPDATE jobs SET
                status = ?,
                annotations = ?,
                annotation_file = ?,
                wav_file = ?,
                detection_count = ?,
                updated_at = ?
            WHERE job_id = ?
        """, (
            JobStatus.DONE,
            json.dumps(annotations),
            annotation_file,
            wav_file,
            len(annotations),
            _now(),
            job_id,
        ))
        self._conn.commit()
        if job_id in self._log_queues:
            self._log_queues[job_id].put_nowait(None)

    # ── Async log streaming ───────────────────────────────────────────────────

    async def stream_logs(self, job_id: str) -> AsyncGenerator[str, None]:
        q = self._log_queues.get(job_id)
        if not q:
            job = self.get(job_id)
            if job:
                for line in job.get("logs", []):
                    yield line
            return
        while True:
            try:
                line = await asyncio.wait_for(q.get(), timeout=120.0)
            except asyncio.TimeoutError:
                break
            if line is None:
                break
            yield line


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
