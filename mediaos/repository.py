"""Small SQLite repository; no external database service is required."""
import os
import sqlite3
from pathlib import Path
from typing import TypeVar
from uuid import UUID
from pydantic import BaseModel
from mediaos.models import AssetRecord, Campaign, JobEvent, ModelBenchmark, Product, ProductionJob, ProductionRun, StoryDraft, StoryIdea
from mediaos.business import BusinessEvent, BusinessTask, Customer, InvoiceDraft, Lead, QuoteDraft

T = TypeVar("T", bound=BaseModel)
MODEL_BY_TYPE = {
    "products": Product, "campaigns": Campaign, "stories": StoryIdea,
    "drafts": StoryDraft, "jobs": ProductionJob, "assets": AssetRecord, "job_events": JobEvent, "runs": ProductionRun, "benchmarks": ModelBenchmark, "customers": Customer, "leads": Lead,
    "business_tasks": BusinessTask, "quote_drafts": QuoteDraft,
    "invoice_drafts": InvoiceDraft, "business_events": BusinessEvent,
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

    def exists(self, entity_type: str, record_id: UUID) -> bool:
        with self._connect() as connection:
            row = connection.execute("SELECT 1 FROM records WHERE entity_type=? AND id=?",
                                     (entity_type, str(record_id))).fetchone()
        return row is not None
