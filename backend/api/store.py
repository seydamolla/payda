"""Thread-safe SQLite JSON persistence for PAYDA V4 projects, jobs, and exports."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.ai.schemas import AnswerKeyEntry, VariantKind

from .schemas import ExportArtifactModel, JobModel, ProjectModel


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class RevisionConflictError(RuntimeError):
    """Raised when client base_rev does not match current authoritative server rev."""

    def __init__(self, current_rev: int, provided_rev: int) -> None:
        super().__init__(
            f"Revision conflict: expected rev {current_rev}, got base_rev {provided_rev}."
        )
        self.current_rev = current_rev
        self.provided_rev = provided_rev


class NotFoundError(KeyError):
    """Raised when a requested project, source, finding, job, or export does not exist."""


class PaydaStore:
    """SQLite-backed document store preserving atomic revision checks."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    rev INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    answer_keys_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS draft_receipts (
                    project_id TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    rev INTEGER NOT NULL,
                    PRIMARY KEY(project_id, operation)
                );
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS exports (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            self._conn.commit()

    def replay_draft(self, pid: str, operation: str, fingerprint: str) -> ProjectModel | None:
        with self._lock:
            receipt = self._conn.execute(
                "SELECT fingerprint, rev FROM draft_receipts WHERE project_id=? AND operation=?",
                (pid, operation),
            ).fetchone()
            if not receipt:
                return None
            current = self.get_project(pid)
            if receipt["fingerprint"] != fingerprint or receipt["rev"] != current.rev:
                raise RevisionConflictError(current.rev, receipt["rev"] - 1)
            return current

    def save_draft(self, project: ProjectModel, base_rev: int | None,
                   operation: str | None, fingerprint: str) -> ProjectModel:
        # Commit the receipt and the snapshot in one transaction, also across concurrent retries.
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            if operation:
                previous = self.replay_draft(project.id, operation, fingerprint)
                if previous:
                    return previous
            if base_rev is None:
                written = self._conn.execute(
                    "INSERT OR IGNORE INTO projects VALUES (?, ?, ?, '{}', ?)",
                    (project.id, project.rev, project.model_dump_json(), project.updated_at),
                )
            else:
                written = self._conn.execute(
                    "UPDATE projects SET rev=?, payload_json=?, updated_at=? WHERE id=? AND rev=?",
                    (project.rev, project.model_dump_json(), project.updated_at, project.id, base_rev),
                )
            if not written.rowcount:
                raise RevisionConflictError(self.get_project(project.id).rev, base_rev or 0)
            if operation:
                self._conn.execute("INSERT INTO draft_receipts VALUES (?, ?, ?, ?)",
                                   (project.id, operation, fingerprint, project.rev))
            return project

    def save_project(
        self,
        project: ProjectModel,
        answer_keys: dict[VariantKind, list[AnswerKeyEntry]] | None = None,
        *,
        expected_rev: int | None = None,
    ) -> ProjectModel:
        with self._lock:
            existing_keys = answer_keys
            if existing_keys is None:
                row = self._conn.execute(
                    "SELECT answer_keys_json FROM projects WHERE id = ?",
                    (project.id,),
                ).fetchone()
                raw_keys = json.loads(row["answer_keys_json"]) if row else {}
            else:
                raw_keys = {
                    kind: [entry.model_dump() for entry in entries]
                    for kind, entries in existing_keys.items()
                }
            if expected_rev is not None:
                cursor = self._conn.execute(
                    """UPDATE projects SET rev = ?, payload_json = ?, answer_keys_json = ?, updated_at = ?
                       WHERE id = ? AND rev = ?""",
                    (project.rev, project.model_dump_json(), json.dumps(raw_keys, ensure_ascii=False),
                     project.updated_at, project.id, expected_rev),
                )
                if cursor.rowcount != 1:
                    self._conn.rollback()
                    current = self.get_project(project.id)
                    raise RevisionConflictError(current.rev, expected_rev)
                self._conn.commit()
                return project
            self._conn.execute(
                """
                INSERT INTO projects (id, rev, payload_json, answer_keys_json, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO NOTHING
                """,
                (
                    project.id,
                    project.rev,
                    project.model_dump_json(),
                    json.dumps(raw_keys, ensure_ascii=False),
                    project.updated_at,
                ),
            )
            self._conn.commit()
            return self.get_project(project.id)

    def get_project(self, project_id: str) -> ProjectModel:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if not row:
                raise NotFoundError(f"Project not found: {project_id}")
            return ProjectModel.model_validate_json(row["payload_json"])

    def get_answer_keys(self, project_id: str) -> dict[str, list[dict[str, Any]]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT answer_keys_json FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if not row:
                raise NotFoundError(f"Project not found: {project_id}")
            data = json.loads(row["answer_keys_json"])
            return data if isinstance(data, dict) else {}

    def list_projects(self) -> list[ProjectModel]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT payload_json FROM projects ORDER BY updated_at DESC"
            ).fetchall()
            return [ProjectModel.model_validate_json(r["payload_json"]) for r in rows]

    def delete_project(self, project_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            self._conn.execute("DELETE FROM draft_receipts WHERE project_id = ?", (project_id,))
            self._conn.execute("DELETE FROM jobs WHERE project_id = ?", (project_id,))
            self._conn.execute("DELETE FROM exports WHERE project_id = ?", (project_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def assert_rev_match(self, project_id: str, base_rev: int) -> ProjectModel:
        project = self.get_project(project_id)
        if project.rev != base_rev:
            raise RevisionConflictError(current_rev=project.rev, provided_rev=base_rev)
        return project

    def save_job(self, job: JobModel) -> JobModel:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO jobs (id, project_id, payload_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (job.id, job.project_id, job.model_dump_json(), job.updated_at),
            )
            self._conn.commit()
            return job

    def get_job(self, job_id: str) -> JobModel:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json FROM jobs WHERE id = ?",
                (job_id,),
            ).fetchone()
            if not row:
                raise NotFoundError(f"Job not found: {job_id}")
            return JobModel.model_validate_json(row["payload_json"])

    def save_export(self, artifact: ExportArtifactModel, file_path: Path) -> ExportArtifactModel:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO exports (id, project_id, payload_json, file_path, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    artifact.id,
                    artifact.project_id,
                    artifact.model_dump_json(),
                    str(file_path),
                    artifact.created_at,
                ),
            )
            self._conn.commit()
            return artifact

    def get_export(self, project_id: str, export_id: str) -> tuple[ExportArtifactModel, Path]:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json, file_path FROM exports WHERE id = ? AND project_id = ?",
                (export_id, project_id),
            ).fetchone()
            if not row:
                raise NotFoundError(f"Export not found: {export_id}")
            return ExportArtifactModel.model_validate_json(row["payload_json"]), Path(row["file_path"])
