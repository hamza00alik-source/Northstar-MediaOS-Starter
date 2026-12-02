"""Small SQLite repository; no external database service is required."""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import TypeVar
from uuid import UUID, uuid4
from pydantic import BaseModel
from mediaos.models import AssetRecord, Campaign, JobEvent, ModelBenchmark, Product, ProductionJob, ProductionRun, StoryDraft, StoryIdea, TaskEvent, TaskRecord, now_utc
from mediaos.business import BusinessEvent, BusinessTask, Customer, InvoiceDraft, Lead, QuoteDraft

T = TypeVar("T", bound=BaseModel)
MODEL_BY_TYPE = {
    "products": Product, "campaigns": Campaign, "stories": StoryIdea,
    "drafts": StoryDraft, "jobs": ProductionJob, "assets": AssetRecord, "job_events": JobEvent, "runs": ProductionRun, "benchmarks": ModelBenchmark, "customers": Customer, "leads": Lead,
    "business_tasks": BusinessTask, "quote_drafts": QuoteDraft,
    "invoice_drafts": InvoiceDraft, "business_events": BusinessEvent, "tasks": TaskRecord,
}


class Repository:
    def __init__(self, database_path: str | Path | None = None):
        self.database_path = str(database_path or os.getenv("MEDIAOS_DB_PATH", "mediaos.db"))
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self):
        with self._connect() as connection:
            connection.execute("""CREATE TABLE IF NOT EXISTS work_tasks (
                id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL, available_at TEXT NOT NULL,
                locked_until TEXT, payload TEXT NOT NULL)""")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_work_tasks_claim ON work_tasks(status, available_at, locked_until)")
            connection.execute("""CREATE TABLE IF NOT EXISTS work_task_events (
                id TEXT PRIMARY KEY, task_id TEXT NOT NULL, event_type TEXT NOT NULL,
                from_status TEXT NOT NULL, to_status TEXT NOT NULL,
                note TEXT NOT NULL, created_at TEXT NOT NULL)""")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_work_task_events_task ON work_task_events(task_id, created_at, id)")
            connection.execute("""CREATE TABLE IF NOT EXISTS records (
                entity_type TEXT NOT NULL, id TEXT NOT NULL, payload TEXT NOT NULL,
                PRIMARY KEY (entity_type, id))""")

    def save(self, entity_type: str, record: T) -> T:
        if entity_type not in MODEL_BY_TYPE:
            raise ValueError(f"Unknown entity type: {entity_type}")
        with self._connect() as connection:
            connection.execute("""INSERT INTO records(entity_type,id,payload) VALUES(?,?,?)
                ON CONFLICT(entity_type,id) DO UPDATE SET payload=excluded.payload""",
                (entity_type, str(record.id), record.model_dump_json()))
        return record

    def get(self, entity_type: str, record_id: UUID):
        model = MODEL_BY_TYPE[entity_type]
        with self._connect() as connection:
            row = connection.execute("SELECT payload FROM records WHERE entity_type=? AND id=?",
                                     (entity_type, str(record_id))).fetchone()
        return model.model_validate_json(row[0]) if row else None

    def list(self, entity_type: str):
        model = MODEL_BY_TYPE[entity_type]
        with self._connect() as connection:
            rows = connection.execute("SELECT payload FROM records WHERE entity_type=? ORDER BY rowid",
                                      (entity_type,)).fetchall()
        return [model.model_validate_json(row[0]) for row in rows]

    def enqueue_task(self, task: TaskRecord) -> TaskRecord:
        """Insert once by idempotency key and record acceptance atomically."""
        with self._connect() as connection:
            cursor = connection.execute(
                """INSERT OR IGNORE INTO work_tasks
                (id,idempotency_key,status,available_at,locked_until,payload)
                VALUES(?,?,?,?,?,?)""",
                (str(task.id), task.idempotency_key, task.status,
                 task.available_at.isoformat(), None, task.model_dump_json()))
            row = connection.execute(
                "SELECT payload FROM work_tasks WHERE idempotency_key=?",
                (task.idempotency_key,)).fetchone()
            if cursor.rowcount:
                self._insert_task_event(connection, TaskEvent(
                    task_id=task.id, event_type="enqueued", from_status="",
                    to_status=task.status, note="Task accepted into durable queue"))
        return TaskRecord.model_validate_json(row[0])

    def get_task(self, task_id: UUID) -> TaskRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM work_tasks WHERE id=?", (str(task_id),)).fetchone()
        return TaskRecord.model_validate_json(row[0]) if row else None

    def list_tasks(self, status: str | None = None) -> list[TaskRecord]:
        with self._connect() as connection:
            if status:
                rows = connection.execute(
                    "SELECT payload FROM work_tasks WHERE status=? ORDER BY available_at,id",
                    (status,)).fetchall()
            else:
                rows = connection.execute(
                    "SELECT payload FROM work_tasks ORDER BY available_at,id").fetchall()
        return [TaskRecord.model_validate_json(row[0]) for row in rows]

    def claim_task(self, lease_seconds: int = 300) -> TaskRecord | None:
        """Atomically claim one due task; expired leases are recoverable and audited."""
        from datetime import timedelta
        now = now_utc()
        lease_end = now + timedelta(seconds=max(1, lease_seconds))
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            # A worker may crash on its final permitted attempt. Expired leases
            # at the retry ceiling must be dead-lettered, never reclaimed again.
            exhausted = connection.execute(
                """SELECT id,payload FROM work_tasks
                WHERE status='running' AND locked_until IS NOT NULL AND locked_until<=?
                  AND CAST(json_extract(payload,'$.attempts') AS INTEGER)>=CAST(json_extract(payload,'$.max_attempts') AS INTEGER)
                ORDER BY available_at,id""",
                (now.isoformat(),)).fetchall()
            for exhausted_id, exhausted_payload in exhausted:
                exhausted_task = TaskRecord.model_validate_json(exhausted_payload)
                exhausted_task.status = "failed"
                exhausted_task.locked_until = None
                exhausted_task.claim_token = None
                exhausted_task.last_error = (
                    exhausted_task.last_error or
                    "Worker lease expired on the final permitted attempt"
                )[:2000]
                exhausted_task.updated_at = now
                connection.execute(
                    """UPDATE work_tasks SET status='failed',locked_until=NULL,payload=?
                    WHERE id=?""",
                    (exhausted_task.model_dump_json(), exhausted_id))
                self._insert_task_event(connection, TaskEvent(
                    task_id=exhausted_task.id, event_type="dead_lettered",
                    from_status="running", to_status="failed",
                    note=exhausted_task.last_error))
            row = connection.execute(
                """SELECT id,payload FROM work_tasks
                WHERE (status='queued' AND available_at<=?)
                   OR (status='running' AND locked_until IS NOT NULL AND locked_until<=?
                       AND CAST(json_extract(payload,'$.attempts') AS INTEGER)<CAST(json_extract(payload,'$.max_attempts') AS INTEGER))
                ORDER BY available_at,id LIMIT 1""",
                (now.isoformat(), now.isoformat())).fetchone()
            if not row:
                connection.commit()
                return None
            task = TaskRecord.model_validate_json(row[1])
            previous_status = task.status
            task.status = "running"
            task.attempts += 1
            task.locked_until = lease_end
            task.claim_token = uuid4()
            task.updated_at = now
            connection.execute(
                """UPDATE work_tasks SET status=?,locked_until=?,payload=? WHERE id=?""",
                (task.status, lease_end.isoformat(), task.model_dump_json(), row[0]))
            self._insert_task_event(connection, TaskEvent(
                task_id=task.id,
                event_type="lease_reclaimed" if previous_status == "running" else "claimed",
                from_status=previous_status, to_status="running",
                note="Expired lease reclaimed" if previous_status == "running" else "Worker claimed task"))
            connection.commit()
        return task

    def extend_task_lease(self, task_id: UUID, claim_token: UUID,
                          lease_seconds: int = 300) -> TaskRecord:
        """Renew a live task lease only while the caller still owns it."""
        from datetime import timedelta
        if lease_seconds < 1 or lease_seconds > 86400:
            raise ValueError("lease_seconds must be between 1 and 86400")
        now = now_utc()
        lease_end = now + timedelta(seconds=lease_seconds)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT payload FROM work_tasks WHERE id=?", (str(task_id),)).fetchone()
            task = TaskRecord.model_validate_json(row[0]) if row else None
            if (not task or task.status != "running"
                    or task.claim_token != claim_token
                    or not task.locked_until or task.locked_until <= now):
                connection.rollback()
                raise ValueError("Cannot renew a missing, expired or foreign task lease")
            task.locked_until = lease_end
            task.updated_at = now
            connection.execute(
                "UPDATE work_tasks SET locked_until=?,payload=? WHERE id=?",
                (lease_end.isoformat(), task.model_dump_json(), str(task.id)))
            self._insert_task_event(connection, TaskEvent(
                task_id=task.id, event_type="lease_renewed",
                from_status="running", to_status="running",
                note=f"Worker renewed lease for {lease_seconds} seconds"))
            connection.commit()
        return task

    def complete_task(self, task_id: UUID, claim_token: UUID,
                      result: dict | None = None) -> TaskRecord:
        """Complete only when the caller still owns the current lease."""
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT payload FROM work_tasks WHERE id=?", (str(task_id),)).fetchone()
            task = TaskRecord.model_validate_json(row[0]) if row else None
            if not task or task.status != "running" or task.claim_token != claim_token:
                connection.rollback()
                raise ValueError("Task lease is missing, expired or owned by another worker")
            task.status = "succeeded"
            task.result = result or {}
            task.locked_until = None
            task.claim_token = None
            task.updated_at = now_utc()
            connection.execute(
                """UPDATE work_tasks SET status=?,locked_until=NULL,payload=? WHERE id=?""",
                (task.status, task.model_dump_json(), str(task.id)))
            self._insert_task_event(connection, TaskEvent(
                task_id=task.id, event_type="completed", from_status="running",
                to_status="succeeded", note="Task handler completed successfully"))
            connection.commit()
        return task

    def fail_task(self, task_id: UUID, claim_token: UUID, error: str,
                  retry_delay_seconds: int = 0) -> TaskRecord:
        """Fail/requeue only when the caller still owns the current lease."""
        from datetime import timedelta
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT payload FROM work_tasks WHERE id=?", (str(task_id),)).fetchone()
            task = TaskRecord.model_validate_json(row[0]) if row else None
            if not task or task.status != "running" or task.claim_token != claim_token:
                connection.rollback()
                raise ValueError("Task lease is missing, expired or owned by another worker")
            task.last_error = str(error)[:2000]
            task.locked_until = None
            task.claim_token = None
            task.updated_at = now_utc()
            if task.attempts < task.max_attempts:
                task.status = "queued"
                task.available_at = now_utc() + timedelta(seconds=max(0, retry_delay_seconds))
            else:
                task.status = "failed"
            connection.execute(
                """UPDATE work_tasks SET status=?,available_at=?,locked_until=NULL,payload=? WHERE id=?""",
                (task.status, task.available_at.isoformat(), task.model_dump_json(), str(task.id)))
            self._insert_task_event(connection, TaskEvent(
                task_id=task.id,
                event_type="retry_scheduled" if task.status == "queued" else "dead_lettered",
                from_status="running", to_status=task.status, note=task.last_error))
            connection.commit()
        return task


    def retry_failed_task(self, task_id: UUID, additional_attempts: int = 2) -> TaskRecord:
        """Explicit operator retry for a dead-letter task, preserving prior audit history."""
        if additional_attempts < 1 or additional_attempts > 5:
            raise ValueError("additional_attempts must be between 1 and 5")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT payload FROM work_tasks WHERE id=?", (str(task_id),)).fetchone()
            task = TaskRecord.model_validate_json(row[0]) if row else None
            if not task:
                connection.rollback()
                raise ValueError("Task not found")
            if task.status != "failed":
                connection.rollback()
                raise ValueError("Only failed tasks can be manually retried")
            if task.max_attempts + additional_attempts > 20:
                connection.rollback()
                raise ValueError("Retry would exceed the maximum lifetime attempt limit of 20")
            previous_status = task.status
            task.max_attempts += additional_attempts
            task.status = "queued"
            task.available_at = now_utc()
            task.locked_until = None
            task.claim_token = None
            task.last_error = ""
            task.updated_at = now_utc()
            connection.execute(
                """UPDATE work_tasks SET status=?,available_at=?,locked_until=NULL,payload=?
                WHERE id=?""",
                (task.status, task.available_at.isoformat(), task.model_dump_json(), str(task.id)))
            self._insert_task_event(connection, TaskEvent(
                task_id=task.id, event_type="manual_retry",
                from_status=previous_status, to_status="queued",
                note=f"Operator granted {additional_attempts} additional attempt(s); lifetime limit is now {task.max_attempts}"))
            connection.commit()
        return task

    def _insert_task_event(self, connection, event: TaskEvent) -> None:
        connection.execute(
            """INSERT INTO work_task_events
            (id,task_id,event_type,from_status,to_status,note,created_at)
            VALUES(?,?,?,?,?,?,?)""",
            (str(event.id), str(event.task_id), event.event_type,
             event.from_status, event.to_status, event.note, event.created_at.isoformat()))

    def list_task_events(self, task_id: UUID) -> list[TaskEvent]:
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT id,task_id,event_type,from_status,to_status,note,created_at
                FROM work_task_events WHERE task_id=? ORDER BY created_at,id""",
                (str(task_id),)).fetchall()
        return [TaskEvent.model_validate({
            "id": row[0], "task_id": row[1], "event_type": row[2],
            "from_status": row[3], "to_status": row[4],
            "note": row[5], "created_at": row[6],
        }) for row in rows]

    def _write_task(self, task: TaskRecord) -> None:
        with self._connect() as connection:
            connection.execute(
                """UPDATE work_tasks SET status=?,available_at=?,locked_until=?,payload=? WHERE id=?""",
                (task.status, task.available_at.isoformat(),
                 task.locked_until.isoformat() if task.locked_until else None,
                 task.model_dump_json(), str(task.id)))

    def exists(self, entity_type: str, record_id: UUID) -> bool:
        with self._connect() as connection:
            row = connection.execute("SELECT 1 FROM records WHERE entity_type=? AND id=?",
                                     (entity_type, str(record_id))).fetchone()
        return row is not None
