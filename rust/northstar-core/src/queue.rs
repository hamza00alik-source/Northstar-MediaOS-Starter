//! SQLite-backed durable queue, compatible with Northstar's v1 Python schema.
//! The Rust queue is additive until parity tests pass; do not run both workers
//! against the same production database during migration.
use chrono::{DateTime, Duration, Utc};
use rusqlite::{params, Connection, OptionalExtension, Transaction, TransactionBehavior};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::path::Path;
use uuid::Uuid;

#[derive(Debug, thiserror::Error)]
pub enum QueueError {
    #[error("sqlite error: {0}")] Sqlite(#[from] rusqlite::Error),
    #[error("json error: {0}")] Json(#[from] serde_json::Error),
    #[error("invalid operation: {0}")] Invalid(String),
    #[error("task not found")] NotFound,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct TaskRecord {
    pub id: Uuid,
    pub task_type: String,
    #[serde(default)] pub payload: Value,
    pub status: String,
    pub idempotency_key: String,
    pub claim_token: Option<Uuid>,
    pub attempts: u32,
    pub max_attempts: u32,
    pub available_at: DateTime<Utc>,
    pub locked_until: Option<DateTime<Utc>>,
    #[serde(default)] pub last_error: String,
    #[serde(default)] pub result: Value,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}
impl TaskRecord {
    pub fn new(task_type: impl Into<String>, idempotency_key: impl Into<String>, payload: Value) -> Self {
        let now = Utc::now();
        Self { id: Uuid::new_v4(), task_type: task_type.into(), payload, status: "queued".into(),
            idempotency_key: idempotency_key.into(), claim_token: None, attempts: 0, max_attempts: 3,
            available_at: now, locked_until: None, last_error: String::new(), result: Value::Object(Default::default()),
            created_at: now, updated_at: now }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct TaskEvent {
    pub id: Uuid,
    pub task_id: Uuid,
    pub event_type: String,
    pub from_status: String,
    pub to_status: String,
    pub note: String,
    pub created_at: DateTime<Utc>,
}
impl TaskEvent {
    fn new(task_id: Uuid, event_type: &str, from_status: &str, to_status: &str, note: impl Into<String>) -> Self {
        Self { id: Uuid::new_v4(), task_id, event_type: event_type.into(), from_status: from_status.into(),
            to_status: to_status.into(), note: note.into(), created_at: Utc::now() }
    }
}

pub struct QueueRepository { connection: Connection }
impl QueueRepository {
    pub fn open(path: impl AsRef<Path>) -> Result<Self, QueueError> {
        let connection = Connection::open(path)?;
        connection.busy_timeout(std::time::Duration::from_secs(10))?;
        connection.pragma_update(None, "foreign_keys", "ON")?;
        let repo = Self { connection };
        repo.initialize()?;
        Ok(repo)
    }
    pub fn open_in_memory() -> Result<Self, QueueError> {
        let connection = Connection::open_in_memory()?;
        connection.pragma_update(None, "foreign_keys", "ON")?;
        let repo = Self { connection };
        repo.initialize()?;
        Ok(repo)
    }
    fn initialize(&self) -> Result<(), QueueError> {
        self.connection.execute_batch(
            "CREATE TABLE IF NOT EXISTS work_tasks (
                id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL, available_at TEXT NOT NULL,
                locked_until TEXT, payload TEXT NOT NULL);
             CREATE INDEX IF NOT EXISTS idx_work_tasks_claim ON work_tasks(status, available_at, locked_until);
             CREATE TABLE IF NOT EXISTS work_task_events (
                id TEXT PRIMARY KEY, task_id TEXT NOT NULL, event_type TEXT NOT NULL,
                from_status TEXT NOT NULL, to_status TEXT NOT NULL,
                note TEXT NOT NULL, created_at TEXT NOT NULL);
             CREATE INDEX IF NOT EXISTS idx_work_task_events_task ON work_task_events(task_id, created_at, id);
             CREATE TABLE IF NOT EXISTS records (
                entity_type TEXT NOT NULL, id TEXT NOT NULL, payload TEXT NOT NULL,
                PRIMARY KEY (entity_type, id));"
        )?;
        Ok(())
    }
    fn insert_event(tx: &Transaction<'_>, event: &TaskEvent) -> Result<(), QueueError> {
        tx.execute("INSERT INTO work_task_events(id,task_id,event_type,from_status,to_status,note,created_at) VALUES(?,?,?,?,?,?,?)",
            params![event.id.to_string(), event.task_id.to_string(), event.event_type, event.from_status,
                event.to_status, event.note, event.created_at.to_rfc3339()])?;
        Ok(())
    }
    fn write_task(tx: &Transaction<'_>, task: &TaskRecord) -> Result<(), QueueError> {
        tx.execute("UPDATE work_tasks SET status=?1,available_at=?2,locked_until=?3,payload=?4 WHERE id=?5",
            params![task.status, task.available_at.to_rfc3339(), task.locked_until.map(|v| v.to_rfc3339()),
                serde_json::to_string(task)?, task.id.to_string()])?;
        Ok(())
    }
    pub fn enqueue(&mut self, task: &TaskRecord) -> Result<TaskRecord, QueueError> {
        if task.task_type.trim().is_empty() || task.idempotency_key.trim().is_empty() {
            return Err(QueueError::Invalid("task_type and idempotency_key must not be empty".into()));
        }
        let tx = self.connection.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let inserted = tx.execute("INSERT OR IGNORE INTO work_tasks(id,idempotency_key,status,available_at,locked_until,payload) VALUES(?,?,?,?,?,?)",
            params![task.id.to_string(), task.idempotency_key, task.status, task.available_at.to_rfc3339(),
                Option::<String>::None, serde_json::to_string(task)?])?;
        let raw: String = tx.query_row("SELECT payload FROM work_tasks WHERE idempotency_key=?1", [&task.idempotency_key], |r| r.get(0))?;
        if inserted == 1 {
            Self::insert_event(&tx, &TaskEvent::new(task.id, "enqueued", "", &task.status, "Task accepted into durable queue"))?;
        }
        tx.commit()?;
        Ok(serde_json::from_str(&raw)?)
    }
    pub fn get(&self, id: Uuid) -> Result<Option<TaskRecord>, QueueError> {
        let raw: Option<String> = self.connection.query_row("SELECT payload FROM work_tasks WHERE id=?1", [id.to_string()], |r| r.get(0)).optional()?;
        raw.map(|s| serde_json::from_str(&s).map_err(QueueError::from)).transpose()
    }
    pub fn list(&self, status: Option<&str>) -> Result<Vec<TaskRecord>, QueueError> {
        let mut stmt = if status.is_some() {
            self.connection.prepare("SELECT payload FROM work_tasks WHERE status=?1 ORDER BY available_at,id")?
        } else {
            self.connection.prepare("SELECT payload FROM work_tasks ORDER BY available_at,id")?
        };
        let mut out = Vec::new();
        if let Some(s) = status {
            let rows = stmt.query_map([s], |r| r.get::<_, String>(0))?;
            for row in rows { out.push(serde_json::from_str(&row?)?); }
        } else {
            let rows = stmt.query_map([], |r| r.get::<_, String>(0))?;
            for row in rows { out.push(serde_json::from_str(&row?)?); }
        }
        Ok(out)
    }
    pub fn claim(&mut self, lease_seconds: i64) -> Result<Option<TaskRecord>, QueueError> { self.claim_matching(None, lease_seconds) }
    pub fn claim_type(&mut self, task_type: &str, lease_seconds: i64) -> Result<Option<TaskRecord>, QueueError> {
        if task_type.trim().is_empty() { return Err(QueueError::Invalid("task_type must not be empty".into())); }
        self.claim_matching(Some(task_type), lease_seconds)
    }
    fn claim_matching(&mut self, task_type: Option<&str>, lease_seconds: i64) -> Result<Option<TaskRecord>, QueueError> {
        let lease = lease_seconds.clamp(1, 86400);
        let now = Utc::now();
        let until = now + Duration::seconds(lease);
        let tx = self.connection.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let mut exhausted_stmt = tx.prepare("SELECT id,payload FROM work_tasks WHERE status='running' AND locked_until IS NOT NULL AND locked_until<=?1 AND CAST(json_extract(payload,'$.attempts') AS INTEGER)>=CAST(json_extract(payload,'$.max_attempts') AS INTEGER) ORDER BY available_at,id")?;
        let exhausted = exhausted_stmt.query_map([now.to_rfc3339()], |r| Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?)))?
            .collect::<Result<Vec<_>, _>>()?;
        drop(exhausted_stmt);
        for (id, raw) in exhausted {
            let mut task: TaskRecord = serde_json::from_str(&raw)?;
            task.status = "failed".into(); task.locked_until = None; task.claim_token = None;
            if task.last_error.is_empty() { task.last_error = "Worker lease expired on the final permitted attempt".into(); }
            task.last_error.truncate(2000); task.updated_at = now;
            tx.execute("UPDATE work_tasks SET status='failed',locked_until=NULL,payload=?1 WHERE id=?2",
                params![serde_json::to_string(&task)?, id])?;
            Self::insert_event(&tx, &TaskEvent::new(task.id, "dead_lettered", "running", "failed", task.last_error.clone()))?;
        }
        let candidate: Option<(String,String)> = tx.query_row(
            "SELECT id,payload FROM work_tasks WHERE ((status='queued' AND available_at<=?1) OR (status='running' AND locked_until IS NOT NULL AND locked_until<=?1 AND CAST(json_extract(payload,'$.attempts') AS INTEGER)<CAST(json_extract(payload,'$.max_attempts') AS INTEGER))) AND (?2 IS NULL OR json_extract(payload,'$.task_type')=?2) ORDER BY available_at,id LIMIT 1",
            params![now.to_rfc3339(), task_type], |r| Ok((r.get(0)?,r.get(1)?))).optional()?;
        let Some((_id, raw)) = candidate else { tx.commit()?; return Ok(None); };
        let mut task: TaskRecord = serde_json::from_str(&raw)?;
        let previous = task.status.clone();
        task.status = "running".into(); task.attempts += 1; task.locked_until = Some(until);
        task.claim_token = Some(Uuid::new_v4()); task.updated_at = now;
        Self::write_task(&tx, &task)?;
        let (kind,note) = if previous == "running" { ("lease_reclaimed","Expired lease reclaimed") } else { ("claimed","Worker claimed task") };
        Self::insert_event(&tx, &TaskEvent::new(task.id, kind, &previous, "running", note))?;
        tx.commit()?;
        Ok(Some(task))
    }
    pub fn extend_lease(&mut self, id: Uuid, token: Uuid, lease_seconds: i64) -> Result<TaskRecord, QueueError> {
        if !(1..=86400).contains(&lease_seconds) { return Err(QueueError::Invalid("lease_seconds must be between 1 and 86400".into())); }
        let now = Utc::now();
        let tx = self.connection.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let raw: Option<String> = tx.query_row("SELECT payload FROM work_tasks WHERE id=?1", [id.to_string()], |r| r.get(0)).optional()?;
        let mut task: TaskRecord = raw.map(|s| serde_json::from_str(&s)).transpose()?.ok_or(QueueError::NotFound)?;
        if task.status != "running" || task.claim_token != Some(token) || task.locked_until.map(|t| t <= now).unwrap_or(true) {
            return Err(QueueError::Invalid("Cannot renew a missing, expired or foreign task lease".into()));
        }
        task.locked_until = Some(now + Duration::seconds(lease_seconds)); task.updated_at = now;
        Self::write_task(&tx, &task)?; tx.commit()?; Ok(task)
    }
    pub fn complete(&mut self, id: Uuid, token: Uuid, result: Value) -> Result<TaskRecord, QueueError> {
        let tx = self.connection.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let raw: Option<String> = tx.query_row("SELECT payload FROM work_tasks WHERE id=?1", [id.to_string()], |r| r.get(0)).optional()?;
        let mut task: TaskRecord = raw.map(|s| serde_json::from_str(&s)).transpose()?.ok_or(QueueError::NotFound)?;
        if task.status != "running" || task.claim_token != Some(token) {
            return Err(QueueError::Invalid("Task lease is missing, expired or owned by another worker".into()));
        }
        task.status = "succeeded".into(); task.result = result; task.locked_until = None; task.claim_token = None; task.updated_at = Utc::now();
        Self::write_task(&tx, &task)?;
        Self::insert_event(&tx, &TaskEvent::new(id, "completed", "running", "succeeded", "Task handler completed successfully"))?;
        tx.commit()?; Ok(task)
    }
    pub fn fail(&mut self, id: Uuid, token: Uuid, error: &str, retry_delay_seconds: i64) -> Result<TaskRecord, QueueError> {
        let tx = self.connection.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let raw: Option<String> = tx.query_row("SELECT payload FROM work_tasks WHERE id=?1", [id.to_string()], |r| r.get(0)).optional()?;
        let mut task: TaskRecord = raw.map(|s| serde_json::from_str(&s)).transpose()?.ok_or(QueueError::NotFound)?;
        if task.status != "running" || task.claim_token != Some(token) {
            return Err(QueueError::Invalid("Task lease is missing, expired or owned by another worker".into()));
        }
        task.last_error = error.chars().take(2000).collect(); task.locked_until = None; task.claim_token = None; task.updated_at = Utc::now();
        if task.attempts < task.max_attempts {
            task.status = "queued".into(); task.available_at = Utc::now() + Duration::seconds(retry_delay_seconds.max(0));
        } else { task.status = "failed".into(); }
        Self::write_task(&tx, &task)?;
        let (event,note) = if task.status == "queued" { ("retry_scheduled", task.last_error.clone()) } else { ("dead_lettered", task.last_error.clone()) };
        Self::insert_event(&tx, &TaskEvent::new(id, event, "running", &task.status, note))?;
        tx.commit()?; Ok(task)
    }
    pub fn retry_failed(&mut self, id: Uuid, additional_attempts: u32) -> Result<TaskRecord, QueueError> {
        if !(1..=5).contains(&additional_attempts) { return Err(QueueError::Invalid("additional_attempts must be between 1 and 5".into())); }
        let now = Utc::now();
        let tx = self.connection.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let raw: Option<String> = tx.query_row("SELECT payload FROM work_tasks WHERE id=?1", [id.to_string()], |r| r.get(0)).optional()?;
        let mut task: TaskRecord = raw.map(|s| serde_json::from_str(&s)).transpose()?.ok_or(QueueError::NotFound)?;
        if task.status != "failed" { return Err(QueueError::Invalid("Only failed tasks can be manually retried".into())); }
        if task.max_attempts + additional_attempts > 20 { return Err(QueueError::Invalid("Retry would exceed the maximum lifetime attempt limit of 20".into())); }
        let previous = task.status.clone();
        task.max_attempts += additional_attempts; task.status = "queued".into(); task.available_at = now;
        task.locked_until = None; task.claim_token = None; task.last_error.clear(); task.updated_at = now;
        Self::write_task(&tx, &task)?;
        Self::insert_event(&tx, &TaskEvent::new(id, "manual_retry", &previous, "queued",
            format!("Operator granted {additional_attempts} additional attempt(s); lifetime limit is now {}", task.max_attempts)))?;
        tx.commit()?; Ok(task)
    }
    pub fn events(&self, id: Uuid) -> Result<Vec<TaskEvent>, QueueError> {
        let mut stmt = self.connection.prepare("SELECT id,task_id,event_type,from_status,to_status,note,created_at FROM work_task_events WHERE task_id=?1 ORDER BY created_at,id")?;
        let rows = stmt.query_map([id.to_string()], |r| {
            let created: String = r.get(6)?;
            Ok(TaskEvent { id: Uuid::parse_str(&r.get::<_,String>(0)?).map_err(|e| rusqlite::Error::FromSqlConversionFailure(0, rusqlite::types::Type::Text, Box::new(e)))?,
                task_id: Uuid::parse_str(&r.get::<_,String>(1)?).map_err(|e| rusqlite::Error::FromSqlConversionFailure(1, rusqlite::types::Type::Text, Box::new(e)))?,
                event_type:r.get(2)?, from_status:r.get(3)?, to_status:r.get(4)?, note:r.get(5)?,
                created_at: DateTime::parse_from_rfc3339(&created).map_err(|e| rusqlite::Error::FromSqlConversionFailure(6, rusqlite::types::Type::Text, Box::new(e)))?.with_timezone(&Utc) })
        })?;
        let mut out=Vec::new(); for row in rows { out.push(row?); } Ok(out)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::tempdir;

    fn repo() -> (tempfile::TempDir, QueueRepository) {
        let dir=tempdir().unwrap(); let db=QueueRepository::open(dir.path().join("queue.sqlite3")).unwrap(); (dir,db)
    }
    #[test] fn enqueue_is_idempotent_and_persists() {
        let (_dir,mut q)=repo(); let t=TaskRecord::new("render","render:1",serde_json::json!({"run_id":"r1"}));
        let a=q.enqueue(&t).unwrap(); let b=q.enqueue(&TaskRecord::new("render","render:1",Value::Null)).unwrap();
        assert_eq!(a.id,b.id); assert_eq!(q.list(None).unwrap().len(),1);
    }
    #[test] fn claim_complete_and_audit() {
        let (_dir,mut q)=repo(); let t=q.enqueue(&TaskRecord::new("render","render:2",Value::Null)).unwrap();
        let c=q.claim(60).unwrap().unwrap(); assert_eq!(c.id,t.id); assert_eq!(c.attempts,1);
        assert!(q.claim(60).unwrap().is_none());
        let done=q.complete(t.id,c.claim_token.unwrap(),serde_json::json!({"asset":"a1"})).unwrap();
        assert_eq!(done.status,"succeeded");
        assert_eq!(q.events(t.id).unwrap().iter().map(|e|e.event_type.as_str()).collect::<Vec<_>>(),vec!["enqueued","claimed","completed"]);
    }
    #[test] fn stale_worker_is_fenced_after_reclaim() {
        let (_dir,mut q)=repo(); let t=q.enqueue(&TaskRecord::new("video","video:1",Value::Null)).unwrap();
        let first=q.claim(1).unwrap().unwrap();
        q.connection.execute("UPDATE work_tasks SET locked_until=?1 WHERE id=?2",
            params![(Utc::now()-Duration::seconds(5)).to_rfc3339(),t.id.to_string()]).unwrap();
        let second=q.claim(60).unwrap().unwrap(); assert_ne!(first.claim_token,second.claim_token);
        assert!(q.complete(t.id,first.claim_token.unwrap(),Value::Null).is_err());
        assert_eq!(q.complete(t.id,second.claim_token.unwrap(),Value::Null).unwrap().status,"succeeded");
    }
    #[test] fn fail_retries_then_dead_letters() {
        let (_dir,mut q)=repo(); let mut t=TaskRecord::new("transcode","transcode:1",Value::Null); t.max_attempts=2;
        let t=q.enqueue(&t).unwrap(); let first=q.claim(60).unwrap().unwrap();
        assert_eq!(q.fail(t.id,first.claim_token.unwrap(),"temporary",0).unwrap().status,"queued");
        let second=q.claim(60).unwrap().unwrap();
        assert_eq!(q.fail(t.id,second.claim_token.unwrap(),"final",0).unwrap().status,"failed");
    }
    #[test] fn explicit_manual_retry_has_audit_and_limit() {
        let (_dir,mut q)=repo(); let mut t=TaskRecord::new("job","job:1",Value::Null); t.max_attempts=1;
        let t=q.enqueue(&t).unwrap(); let c=q.claim(60).unwrap().unwrap();
        q.fail(t.id,c.claim_token.unwrap(),"failed",0).unwrap();
        let retry=q.retry_failed(t.id,2).unwrap(); assert_eq!(retry.max_attempts,3);
        assert_eq!(q.events(t.id).unwrap().last().unwrap().event_type,"manual_retry");
    }
    #[test] fn typed_claim_does_not_steal_other_task_types() {
        let (_dir,mut q)=repo();
        let a=q.enqueue(&TaskRecord::new("other.worker","other:1",Value::Null)).unwrap();
        let b=q.enqueue(&TaskRecord::new("production.cpu_render","cpu:1",Value::Null)).unwrap();
        let claimed=q.claim_type("production.cpu_render",60).unwrap().unwrap();
        assert_eq!(claimed.id,b.id);
        assert_eq!(q.get(a.id).unwrap().unwrap().status,"queued");
    }
    #[test] fn opens_legacy_python_schema_without_migration() {
        let (_dir,mut q)=repo();
        let t=TaskRecord::new("legacy","legacy:1",Value::Null);
        q.enqueue(&t).unwrap();
        let raw:String=q.connection.query_row("SELECT payload FROM work_tasks WHERE id=?1",[t.id.to_string()],|r|r.get(0)).unwrap();
        let parsed:Value=serde_json::from_str(&raw).unwrap();
        for field in ["id","task_type","payload","status","idempotency_key","claim_token","attempts","max_attempts","available_at","locked_until","last_error","result","created_at","updated_at"] {
            assert!(parsed.get(field).is_some(), "missing compatibility field {field}");
        }
    }
}
