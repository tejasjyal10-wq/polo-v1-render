"""Persistent SQLite memory for projects, character canon, notes, plans and jobs."""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .schemas import CharacterCard


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ContinuityConflict(ValueError):
    pass


class MemoryStore:
    def __init__(self, database_path: str):
        self.database_path = database_path
        self._uri = database_path == ":memory:"
        self._dsn = f"file:polo-{uuid.uuid4().hex}?mode=memory&cache=shared" if self._uri else database_path
        self._anchor = sqlite3.connect(self._dsn, timeout=30, uri=True) if self._uri else None
        if not self._uri:
            Path(database_path).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._dsn, timeout=30, uri=self._uri)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def health_check(self) -> bool:
        """Verify that the configured SQLite database can execute a query."""
        with self._connection() as conn:
            row = conn.execute("SELECT 1").fetchone()
        return bool(row and row[0] == 1)

    def initialize(self) -> None:
        with self._connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS characters (
                    project_id TEXT NOT NULL,
                    character_id TEXT NOT NULL,
                    data_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(project_id, character_id),
                    FOREIGN KEY(project_id) REFERENCES projects(project_id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS memory_notes (
                    note_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(project_id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS saved_plans (
                    plan_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    plan_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(project_id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS backup_imports (
                    backup_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    imported_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    job_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    result_json TEXT,
                    error TEXT,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(project_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_jobs_status_created ON jobs(status, created_at);
                INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (1, CURRENT_TIMESTAMP);
                INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (2, CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS story_states (
                    project_id TEXT PRIMARY KEY,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(project_id) ON DELETE CASCADE
                );
                INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (3, CURRENT_TIMESTAMP);
                """
            )

    def ensure_project(self, project_id: str) -> None:
        now = utc_now()
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO projects(project_id, created_at, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(project_id) DO UPDATE SET updated_at=excluded.updated_at",
                (project_id, now, now),
            )

    def save_character(
        self, project_id: str, character: CharacterCard | dict[str, Any], allow_identity_update: bool = False
    ) -> CharacterCard:
        card = character if isinstance(character, CharacterCard) else CharacterCard.model_validate(character)
        self.ensure_project(project_id)
        now = utc_now()
        data = card.model_dump()
        with self._connection() as conn:
            row = conn.execute(
                "SELECT data_json FROM characters WHERE project_id=? AND character_id=?",
                (project_id, card.id),
            ).fetchone()
            if row:
                existing = json.loads(row["data_json"])
                identity_fields = ("name", "appearance", "outfit", "voice", "personality")
                changed = [field for field in identity_fields if existing.get(field) != data.get(field)]
                if changed and not allow_identity_update:
                    raise ContinuityConflict(
                        f"Character '{card.id}' is locked. Explicitly allow an identity update to change: "
                        + ", ".join(changed)
                    )
            conn.execute(
                "INSERT INTO characters(project_id, character_id, data_json, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?) ON CONFLICT(project_id, character_id) DO UPDATE SET "
                "data_json=excluded.data_json, updated_at=excluded.updated_at",
                (project_id, card.id, json.dumps(data, ensure_ascii=False), now, now),
            )
        return card

    def list_characters(self, project_id: str) -> list[CharacterCard]:
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT data_json FROM characters WHERE project_id=? ORDER BY created_at, character_id",
                (project_id,),
            ).fetchall()
        return [CharacterCard.model_validate(json.loads(row["data_json"])) for row in rows]

    def add_note(self, project_id: str, note: str) -> str:
        self.ensure_project(project_id)
        note_id = str(uuid.uuid4())
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO memory_notes(note_id, project_id, note, created_at) VALUES (?, ?, ?, ?)",
                (note_id, project_id, note.strip(), utc_now()),
            )
        return note_id

    def list_notes(self, project_id: str, limit: int = 100) -> list[str]:
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT note FROM memory_notes WHERE project_id=? ORDER BY created_at DESC LIMIT ?",
                (project_id, limit),
            ).fetchall()
        return [row["note"] for row in rows]

    def get_context(self, project_id: str) -> dict[str, Any]:
        return {
            "characters": [card.model_dump() for card in self.list_characters(project_id)],
            "notes": self.list_notes(project_id),
        }

    def save_plan(self, project_id: str, plan: dict[str, Any]) -> str:
        self.ensure_project(project_id)
        plan_id = str(uuid.uuid4())
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO saved_plans(plan_id, project_id, plan_json, created_at) VALUES (?, ?, ?, ?)",
                (plan_id, project_id, json.dumps(plan, ensure_ascii=False), utc_now()),
            )
        return plan_id


    def save_story_state(self, project_id: str, state: dict[str, Any]) -> None:
        self.ensure_project(project_id)
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO story_states(project_id, state_json, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(project_id) DO UPDATE SET state_json=excluded.state_json, updated_at=excluded.updated_at",
                (project_id, json.dumps(state, ensure_ascii=False), utc_now()),
            )

    def get_story_state(self, project_id: str) -> dict[str, Any] | None:
        with self._connection() as conn:
            row = conn.execute("SELECT state_json FROM story_states WHERE project_id=?", (project_id,)).fetchone()
        return json.loads(row["state_json"]) if row else None

    def retrieve_context(self, project_id: str, query: str = "", limit: int = 20) -> dict[str, Any]:
        """Return project-scoped context with lightweight lexical relevance ranking."""
        query_terms = {term.lower() for term in query.split() if len(term) > 2}
        notes = self.list_notes(project_id, max(100, limit * 5))
        scored = []
        for note in notes:
            score = sum(1 for term in query_terms if term in note.lower())
            scored.append((score, note))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return {
            "characters": [card.model_dump() for card in self.list_characters(project_id)],
            "story_state": self.get_story_state(project_id),
            "notes": [note for score, note in scored[:limit]],
        }

    def export_project(self, project_id: str) -> dict[str, Any]:
        """Export portable project state, deliberately excluding jobs."""
        with self._connection() as conn:
            project = conn.execute(
                "SELECT project_id, created_at, updated_at FROM projects WHERE project_id=?", (project_id,)
            ).fetchone()
            if not project:
                raise KeyError(f"Project '{project_id}' not found.")
            characters = conn.execute(
                "SELECT character_id, data_json, created_at, updated_at FROM characters "
                "WHERE project_id=? ORDER BY created_at, character_id", (project_id,)
            ).fetchall()
            notes = conn.execute(
                "SELECT note_id, note, created_at FROM memory_notes WHERE project_id=? ORDER BY created_at, note_id",
                (project_id,),
            ).fetchall()
            plans = conn.execute(
                "SELECT plan_id, plan_json, created_at FROM saved_plans WHERE project_id=? ORDER BY created_at, plan_id",
                (project_id,),
            ).fetchall()
        return {
            "backup_format": "polo-project-backup",
            "backup_version": 1,
            "backup_id": str(uuid.uuid4()),
            "exported_at": utc_now(),
            "project": dict(project),
            "characters": [
                {**dict(row), "data": json.loads(row["data_json"])} for row in characters
            ],
            "memory_notes": [dict(row) for row in notes],
            "saved_plans": [
                {**dict(row), "plan": json.loads(row["plan_json"])} for row in plans
            ],
        }

    def import_project(self, backup: dict[str, Any]) -> str:
        """Validate and atomically import a project backup. Jobs are never restored."""
        from .backup import validate_backup

        validated = validate_backup(backup)
        project = validated["project"]
        project_id = project["project_id"]
        backup_id = validated["backup_id"]
        now = utc_now()
        with self._connection() as conn:
            if conn.execute("SELECT 1 FROM backup_imports WHERE backup_id=?", (backup_id,)).fetchone():
                raise ValueError(f"Backup '{backup_id}' has already been imported.")
            if conn.execute("SELECT 1 FROM projects WHERE project_id=?", (project_id,)).fetchone():
                raise ValueError(f"Project '{project_id}' already exists; refusing to overwrite it.")
            conn.execute(
                "INSERT INTO projects(project_id, created_at, updated_at) VALUES (?, ?, ?)",
                (project_id, project["created_at"], project["updated_at"]),
            )
            for row in validated["characters"]:
                conn.execute(
                    "INSERT INTO characters(project_id, character_id, data_json, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (project_id, row["character_id"], json.dumps(row["data"], ensure_ascii=False), row["created_at"], row["updated_at"]),
                )
            for row in validated["memory_notes"]:
                conn.execute(
                    "INSERT INTO memory_notes(note_id, project_id, note, created_at) VALUES (?, ?, ?, ?)",
                    (row["note_id"], project_id, row["note"], row["created_at"]),
                )
            for row in validated["saved_plans"]:
                conn.execute(
                    "INSERT INTO saved_plans(plan_id, project_id, plan_json, created_at) VALUES (?, ?, ?, ?)",
                    (row["plan_id"], project_id, json.dumps(row["plan"], ensure_ascii=False), row["created_at"]),
                )
            conn.execute(
                "INSERT INTO backup_imports(backup_id, project_id, imported_at) VALUES (?, ?, ?)",
                (backup_id, project_id, now),
            )
        return project_id

    def create_job(self, project_id: str, job_type: str, payload: dict[str, Any]) -> str:
        self.ensure_project(project_id)
        job_id = str(uuid.uuid4())
        now = utc_now()
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO jobs(job_id, project_id, job_type, status, payload_json, created_at, updated_at) "
                "VALUES (?, ?, ?, 'queued', ?, ?, ?)",
                (job_id, project_id, job_type, json.dumps(payload, ensure_ascii=False), now, now),
            )
        return job_id

    def claim_next_job(self) -> dict[str, Any] | None:
        with self._connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM jobs WHERE status='queued' ORDER BY created_at LIMIT 1"
            ).fetchone()
            if not row:
                return None
            updated = conn.execute(
                "UPDATE jobs SET status='running', attempts=attempts+1, updated_at=? "
                "WHERE job_id=? AND status='queued'",
                (utc_now(), row["job_id"]),
            )
            if updated.rowcount != 1:
                return None
            return {
                "job_id": row["job_id"],
                "project_id": row["project_id"],
                "job_type": row["job_type"],
                "payload": json.loads(row["payload_json"]),
                "attempts": row["attempts"] + 1,
            }

    def update_job_payload(self, job_id: str, payload: dict[str, Any]) -> None:
        """Persist external task IDs so a worker restart can resume instead of resubmitting."""
        with self._connection() as conn:
            conn.execute(
                "UPDATE jobs SET payload_json=?, updated_at=? WHERE job_id=?",
                (json.dumps(payload, ensure_ascii=False), utc_now(), job_id),
            )

    def complete_job(self, job_id: str, result: dict[str, Any]) -> None:
        with self._connection() as conn:
            conn.execute(
                "UPDATE jobs SET status='completed', result_json=?, error=NULL, updated_at=? WHERE job_id=?",
                (json.dumps(result, ensure_ascii=False), utc_now(), job_id),
            )

    def fail_job(self, job_id: str, error: str, max_attempts: int = 3) -> None:
        with self._connection() as conn:
            row = conn.execute("SELECT attempts FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if not row:
                return
            status = "queued" if row["attempts"] < max_attempts else "failed"
            conn.execute(
                "UPDATE jobs SET status=?, error=?, updated_at=? WHERE job_id=?",
                (status, error[:2000], utc_now(), job_id),
            )

    def recover_interrupted_jobs(self, max_attempts: int = 3) -> int:
        """Requeue interrupted work on worker startup; use one worker process per DB."""
        with self._connection() as conn:
            conn.execute(
                "UPDATE jobs SET status=CASE WHEN attempts < ? THEN 'queued' ELSE 'failed' END, "
                "error='Worker restarted before this job finished.', updated_at=? WHERE status='running'",
                (max_attempts, utc_now()),
            )
            return conn.execute("SELECT changes() AS count").fetchone()["count"]

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        if not row:
            return None
        return {
            "job_id": row["job_id"],
            "project_id": row["project_id"],
            "job_type": row["job_type"],
            "status": row["status"],
            "payload": json.loads(row["payload_json"]),
            "result": json.loads(row["result_json"]) if row["result_json"] else None,
            "error": row["error"],
            "attempts": row["attempts"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
