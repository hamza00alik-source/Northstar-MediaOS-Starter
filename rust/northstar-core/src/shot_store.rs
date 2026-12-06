//! Durable SQLite storage for shot packets and lifecycle state.
use crate::engine_registry::{DeviceProfile, EngineRegistry, RouteConsent, RouteRequest, RoutingError};
use crate::shot_pipeline::{ShotJob, ShotPacket, ShotJobState};
use rusqlite::{params, Connection, OptionalExtension};
use sha2::{Digest, Sha256};
use std::path::Path;
use thiserror::Error;

#[derive(Debug, Error)]
pub enum StoreError {
    #[error("sqlite: {0}")] Sqlite(#[from] rusqlite::Error),
    #[error("json: {0}")] Json(#[from] serde_json::Error),
    #[error("job already exists: {0}")] AlreadyExists(String),
    #[error("job not found: {0}")] NotFound(String),
    #[error("concurrent or stale update: {0}")] Conflict(String),
    #[error("packet and job identifiers do not match")] IdentifierMismatch,
    #[error("invalid job state transition: {0:?} to {1:?}")] InvalidTransition(ShotJobState, ShotJobState),
    #[error("engine routing failed: {0}")] Routing(#[from] RoutingError),
    #[error("no installed, licensed, device-compatible engine for job: {0}")] NoEligibleEngine(String),
    #[error("selected engine runtime does not match the job's approved processing mode: {0}")] EngineModeMismatch(String),
}

pub fn sha256_bytes(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}

pub fn verify_asset_digest(expected: &str, bytes: &[u8]) -> bool {
    expected.len() == 64
        && expected.bytes().all(|b| b.is_ascii_hexdigit())
        && sha256_bytes(bytes) == expected.to_ascii_lowercase()
}

/// Per-shot generation requirements used for a fresh registry decision.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct BatchRouteRequest {
    pub job_id: String,
    pub request: RouteRequest,
}

/// SQLite store. Packets are immutable snapshots; job transitions use
/// compare-and-swap against the expected previous state.
pub struct ShotStore { db: Connection }

impl ShotStore {
    pub fn open(path: impl AsRef<Path>) -> Result<Self, StoreError> {
        let db = Connection::open(path)?;
        db.busy_timeout(std::time::Duration::from_secs(10))?;
        let store = Self { db };
        store.initialize()?;
        Ok(store)
    }

    pub fn open_in_memory() -> Result<Self, StoreError> {
        let store = Self { db: Connection::open_in_memory()? };
        store.initialize()?;
        Ok(store)
    }

    fn initialize(&self) -> Result<(), StoreError> {
        self.db.execute_batch("PRAGMA foreign_keys=ON;
          CREATE TABLE IF NOT EXISTS ns_shot_jobs(
            job_id TEXT PRIMARY KEY,
            shot_id TEXT NOT NULL,
            state TEXT NOT NULL,
            packet_json TEXT NOT NULL,
            job_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
          );
          CREATE INDEX IF NOT EXISTS ns_shot_jobs_state ON ns_shot_jobs(state,updated_at);")?;
        Ok(())
    }

    pub fn create(&mut self, packet: &ShotPacket, job: &ShotJob) -> Result<(), StoreError> {
        if packet.shot_id != job.shot_id || job.state != ShotJobState::Draft || job.job_id.trim().is_empty() {
            return Err(StoreError::IdentifierMismatch);
        }
        let now = chrono::Utc::now().to_rfc3339();
        let changed = self.db.execute(
            "INSERT OR IGNORE INTO ns_shot_jobs(job_id,shot_id,state,packet_json,job_json,created_at,updated_at) VALUES(?1,?2,?3,?4,?5,?6,?6)",
            params![job.job_id, job.shot_id, format!("{:?}",job.state), serde_json::to_string(packet)?, serde_json::to_string(job)?, now])?;
        if changed == 0 { return Err(StoreError::AlreadyExists(job.job_id.clone())); }
        Ok(())
    }

    /// Atomically persist a complete set of draft shot jobs.
    /// Either every packet/job pair is inserted, or none are.
    pub fn create_batch(&mut self, entries: &[(ShotPacket, ShotJob)]) -> Result<(), StoreError> {
        let mut job_ids = std::collections::BTreeSet::new();
        let mut shot_ids = std::collections::BTreeSet::new();
        for (packet, job) in entries {
            if packet.shot_id != job.shot_id
                || job.state != ShotJobState::Draft
                || job.job_id.trim().is_empty()
            {
                return Err(StoreError::IdentifierMismatch);
            }
            if !job_ids.insert(job.job_id.as_str()) || !shot_ids.insert(job.shot_id.as_str()) {
                return Err(StoreError::IdentifierMismatch);
            }
        }

        let tx = self.db.transaction()?;
        let now = chrono::Utc::now().to_rfc3339();
        for (packet, job) in entries {
            let changed = tx.execute(
                "INSERT OR IGNORE INTO ns_shot_jobs(job_id,shot_id,state,packet_json,job_json,created_at,updated_at) VALUES(?1,?2,?3,?4,?5,?6,?6)",
                params![job.job_id, job.shot_id, format!("{:?}", job.state),
                    serde_json::to_string(packet)?, serde_json::to_string(job)?, now],
            )?;
            if changed == 0 {
                return Err(StoreError::AlreadyExists(job.job_id.clone()));
            }
        }
        tx.commit()?;
        Ok(())
    }

    /// Move a complete set of persisted Draft jobs into AwaitingApproval atomically.
    /// This does not grant approval, select an engine, or enqueue execution.
    pub fn submit_batch_for_approval(&mut self, job_ids: &[String]) -> Result<Vec<ShotJob>, StoreError> {
        if job_ids.is_empty() {
            return Err(StoreError::IdentifierMismatch);
        }
        let mut unique = std::collections::BTreeSet::new();
        if job_ids.iter().any(|id| id.trim().is_empty() || !unique.insert(id.as_str())) {
            return Err(StoreError::IdentifierMismatch);
        }

        let tx = self.db.transaction()?;
        let mut submitted = Vec::with_capacity(job_ids.len());
        for job_id in job_ids {
            let raw: Option<(String, String)> = tx.query_row(
                "SELECT packet_json,job_json FROM ns_shot_jobs WHERE job_id=?1",
                [job_id],
                |row| Ok((row.get(0)?, row.get(1)?)),
            ).optional()?;
            let (packet_json, job_json) = raw.ok_or_else(|| StoreError::NotFound(job_id.clone()))?;
            let packet: ShotPacket = serde_json::from_str(&packet_json)?;
            let mut job: ShotJob = serde_json::from_str(&job_json)?;
            if packet.shot_id != job.shot_id || job.job_id != *job_id {
                return Err(StoreError::IdentifierMismatch);
            }
            let previous = job.state;
            job.submit_for_approval().map_err(|_| StoreError::InvalidTransition(previous, ShotJobState::AwaitingApproval))?;
            let changed = tx.execute(
                "UPDATE ns_shot_jobs SET state=?1,job_json=?2,updated_at=?3 WHERE job_id=?4 AND state=?5",
                params![format!("{:?}", job.state), serde_json::to_string(&job)?,
                    chrono::Utc::now().to_rfc3339(), job_id, format!("{:?}", previous)],
            )?;
            if changed != 1 {
                return Err(StoreError::Conflict(job_id.clone()));
            }
            submitted.push(job);
        }
        tx.commit()?;
        Ok(submitted)
    }

    /// Route and queue a complete approved batch in one SQLite transaction.
    /// Consent is derived from each persisted job's approval record, never from
    /// caller-supplied flags. Every route is re-evaluated against the live registry
    /// and device profile; if any shot has no eligible engine, none are queued.
    pub fn queue_approved_batch(
        &mut self,
        requests: &[BatchRouteRequest],
        registry: &EngineRegistry,
        device: DeviceProfile,
    ) -> Result<Vec<ShotJob>, StoreError> {
        if requests.is_empty() {
            return Err(StoreError::IdentifierMismatch);
        }
        let mut unique = std::collections::BTreeSet::new();
        if requests.iter().any(|item| item.job_id.trim().is_empty() || !unique.insert(item.job_id.as_str())) {
            return Err(StoreError::IdentifierMismatch);
        }

        let tx = self.db.transaction()?;
        let mut queued = Vec::with_capacity(requests.len());
        for item in requests {
            let raw: Option<(String, String)> = tx.query_row(
                "SELECT packet_json,job_json FROM ns_shot_jobs WHERE job_id=?1",
                [&item.job_id],
                |row| Ok((row.get(0)?, row.get(1)?)),
            ).optional()?;
            let (packet_json, job_json) = raw.ok_or_else(|| StoreError::NotFound(item.job_id.clone()))?;
            let packet: ShotPacket = serde_json::from_str(&packet_json)?;
            let mut job: ShotJob = serde_json::from_str(&job_json)?;
            if packet.shot_id != job.shot_id || job.job_id != item.job_id {
                return Err(StoreError::IdentifierMismatch);
            }
            let needs_references = !packet.assets.is_empty();
            let expected_modality = if needs_references {
                crate::engine_registry::EngineModality::ImageToVideo
            } else {
                crate::engine_registry::EngineModality::TextToVideo
            };
            if item.request.duration_seconds != packet.duration_seconds
                || item.request.needs_reference_images != needs_references
                || item.request.modality != expected_modality
            {
                return Err(StoreError::IdentifierMismatch);
            }
            let previous = job.state;
            if previous != ShotJobState::Approved {
                return Err(StoreError::InvalidTransition(previous, ShotJobState::Queued));
            }
            let consent = RouteConsent {
                external_processing_approved_for_job: job.approvals.hosted_processing,
                cost_approved_for_job: job.approvals.cost,
            };
            let decision = registry.route(&item.request, device, consent)?;
            let engine_id = decision.selected_engine_id.ok_or_else(|| StoreError::NoEligibleEngine(item.job_id.clone()))?;
            let engine = registry.engines().iter().find(|engine| engine.id == engine_id)
                .ok_or_else(|| StoreError::NoEligibleEngine(item.job_id.clone()))?;
            if (engine.runtime == crate::engine_registry::EngineRuntime::Hosted) != job.hosted {
                return Err(StoreError::EngineModeMismatch(item.job_id.clone()));
            }
            job.queue(engine_id, true)
                .map_err(|_| StoreError::InvalidTransition(previous, ShotJobState::Queued))?;
            let changed = tx.execute(
                "UPDATE ns_shot_jobs SET state=?1,job_json=?2,updated_at=?3 WHERE job_id=?4 AND state=?5",
                params![format!("{:?}", job.state), serde_json::to_string(&job)?,
                    chrono::Utc::now().to_rfc3339(), item.job_id, format!("{:?}", previous)],
            )?;
            if changed != 1 {
                return Err(StoreError::Conflict(item.job_id.clone()));
            }
            queued.push(job);
        }
        tx.commit()?;
        Ok(queued)
    }

    pub fn load(&self, job_id: &str) -> Result<(ShotPacket, ShotJob), StoreError> {
        let raw: Option<(String,String)> = self.db.query_row(
            "SELECT packet_json,job_json FROM ns_shot_jobs WHERE job_id=?1", [job_id],
            |r| Ok((r.get(0)?,r.get(1)?))).optional()?;
        let (packet,job) = raw.ok_or_else(|| StoreError::NotFound(job_id.to_string()))?;
        Ok((serde_json::from_str(&packet)?,serde_json::from_str(&job)?))
    }

    pub fn save_job(&mut self, job: &ShotJob, expected_state: ShotJobState) -> Result<(), StoreError> {
        let (packet, previous) = self.load(&job.job_id)?;
        if packet.shot_id != job.shot_id || previous.job_id != job.job_id {
            return Err(StoreError::IdentifierMismatch);
        }
        if previous.state != expected_state {
            return Err(StoreError::Conflict(job.job_id.clone()));
        }
        if !valid_transition(previous.state, job.state) {
            return Err(StoreError::InvalidTransition(previous.state, job.state));
        }
        let changed = self.db.execute(
            "UPDATE ns_shot_jobs SET state=?1,job_json=?2,updated_at=?3 WHERE job_id=?4 AND state=?5",
            params![format!("{:?}",job.state),serde_json::to_string(job)?,chrono::Utc::now().to_rfc3339(),job.job_id,format!("{:?}",expected_state)])?;
        if changed == 0 {
            let exists: bool = self.db.query_row("SELECT EXISTS(SELECT 1 FROM ns_shot_jobs WHERE job_id=?1)",[&job.job_id],|r|r.get(0))?;
            if !exists { return Err(StoreError::NotFound(job.job_id.clone())); }
            return Err(StoreError::Conflict(job.job_id.clone()));
        }
        Ok(())
    }

    pub fn list_by_state(&self, state: ShotJobState, limit: u32) -> Result<Vec<ShotJob>, StoreError> {
        let mut stmt = self.db.prepare("SELECT job_json FROM ns_shot_jobs WHERE state=?1 ORDER BY created_at,job_id LIMIT ?2")?;
        let rows = stmt.query_map(params![format!("{:?}",state),limit.min(1000)],|r|r.get::<_,String>(0))?;
        rows.map(|r| Ok(serde_json::from_str(&r?)?)).collect()
    }
}

fn valid_transition(from: ShotJobState, to: ShotJobState) -> bool {
    use ShotJobState::*;
    matches!((from, to),
        (Draft, AwaitingApproval) | (AwaitingApproval, Approved) |
        (Approved, Queued) | (Queued, Running) | (Running, Succeeded) |
        (Running, Failed) | (Draft, Cancelled) | (AwaitingApproval, Cancelled) |
        (Approved, Cancelled) | (Queued, Cancelled) | (Running, Cancelled) |
        (Failed, Queued))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::shot_pipeline::{CharacterPacket, AssetRecord};

    fn packet() -> ShotPacket {
        ShotPacket {
            schema_version:1, project_id:"p1".into(), project_title:"Pilot".into(),
            scene_id:"sc1".into(), scene_title:"Scene".into(), shot_id:"s1".into(),
            shot_order:1, prompt:"A character enters".into(), negative_prompt:None,
            duration_seconds:5, aspect_ratio:"16:9".into(), location_id:"loc1".into(),
            location_description:"Cafe".into(), continuity_rules:vec![], continuity_notes:vec![],
            predecessor_shot_id:None, characters:Vec::<CharacterPacket>::new(),
            assets:Vec::<AssetRecord>::new(), required_engine_capabilities:vec![],
        }
    }

    #[test]
    fn batch_submission_moves_all_drafts_to_review_without_approving_them() {
        let mut store = ShotStore::open_in_memory().unwrap();
        let mut first_packet = packet();
        let mut second_packet = packet();
        second_packet.shot_id = "s2".into();
        let first = ShotJob::new("job1", "s1", false);
        let second = ShotJob::new("job2", "s2", false);
        store.create_batch(&[(first_packet.clone(), first), (second_packet, second)]).unwrap();

        let submitted = store.submit_batch_for_approval(&["job1".into(), "job2".into()]).unwrap();
        assert_eq!(submitted.len(), 2);
        assert!(submitted.iter().all(|job| job.state == ShotJobState::AwaitingApproval));
        assert!(submitted.iter().all(|job| !job.approvals.generation && !job.approvals.license));
        assert_eq!(store.list_by_state(ShotJobState::Draft, 10).unwrap().len(), 0);
        assert_eq!(store.list_by_state(ShotJobState::AwaitingApproval, 10).unwrap().len(), 2);
    }

    #[test]
    fn batch_submission_rolls_back_if_any_job_is_missing_or_not_draft() {
        let mut store = ShotStore::open_in_memory().unwrap();
        let p = packet();
        store.create(&p, &ShotJob::new("job1", "s1", false)).unwrap();
        assert!(matches!(
            store.submit_batch_for_approval(&["job1".into(), "missing".into()]),
            Err(StoreError::NotFound(_))
        ));
        assert_eq!(store.load("job1").unwrap().1.state, ShotJobState::Draft);
        store.submit_batch_for_approval(&["job1".into()]).unwrap();
        assert!(matches!(
            store.submit_batch_for_approval(&["job1".into()]),
            Err(StoreError::InvalidTransition(_, _))
        ));
        assert_eq!(store.load("job1").unwrap().1.state, ShotJobState::AwaitingApproval);
    }

    fn local_registry() -> EngineRegistry {
        use crate::engine_registry::{Availability, EngineModality, EngineProfile, EngineRuntime, LicenseReview};
        EngineRegistry::new(vec![EngineProfile {
            id: "local-cpu".into(), name: "Local CPU test".into(), revision: "test-1".into(),
            runtime: EngineRuntime::Local, modalities: vec![EngineModality::TextToVideo],
            availability: Availability::Installed, license_review: LicenseReview::ReviewedForUse,
            license_note: "Test fixture".into(), requires_gpu: false, minimum_ram_mb: Some(512),
            minimum_vram_mb: None, max_clip_seconds: Some(10), max_width: Some(1280),
            max_height: Some(720), supports_reference_images: true, supports_seed: true,
            external_processing: false, cost_may_apply: false,
        }]).unwrap()
    }

    fn route_request(job_id: &str) -> BatchRouteRequest {
        use crate::engine_registry::EngineModality;
        BatchRouteRequest {
            job_id: job_id.into(),
            request: RouteRequest {
                modality: EngineModality::TextToVideo, duration_seconds: 5,
                width: 640, height: 360, needs_reference_images: false,
                deterministic_seed_required: false,
            },
        }
    }

    fn approve_local_jobs(store: &mut ShotStore, job_ids: &[&str]) {
        use crate::shot_pipeline::JobApprovals;
        let ids = job_ids.iter().map(|id| (*id).to_string()).collect::<Vec<_>>();
        store.submit_batch_for_approval(&ids).unwrap();
        for id in job_ids {
            let (_, mut job) = store.load(id).unwrap();
            job.approve(JobApprovals {
                generation: true, license: true, hosted_processing: false, cost: false,
            }).unwrap();
            store.save_job(&job, ShotJobState::AwaitingApproval).unwrap();
        }
    }

    #[test]
    fn approved_batch_is_routed_and_queued_atomically() {
        let mut store = ShotStore::open_in_memory().unwrap();
        let p1 = packet();
        let mut p2 = packet();
        p2.shot_id = "s2".into();
        store.create_batch(&[
            (p1, ShotJob::new("job1", "s1", false)),
            (p2, ShotJob::new("job2", "s2", false)),
        ]).unwrap();
        approve_local_jobs(&mut store, &["job1", "job2"]);

        let device = DeviceProfile { ram_mb: Some(4096), vram_mb: None, has_gpu: false, offline_only: true };
        let queued = store.queue_approved_batch(
            &[route_request("job1"), route_request("job2")],
            &local_registry(), device,
        ).unwrap();
        assert_eq!(queued.len(), 2);
        assert!(queued.iter().all(|job| job.state == ShotJobState::Queued));
        assert!(queued.iter().all(|job| job.engine_id.as_deref() == Some("local-cpu")));
        assert_eq!(store.list_by_state(ShotJobState::Queued, 10).unwrap().len(), 2);
    }

    #[test]
    fn approved_batch_rolls_back_if_any_shot_has_no_eligible_engine() {
        let mut store = ShotStore::open_in_memory().unwrap();
        let p1 = packet();
        let mut p2 = packet();
        p2.shot_id = "s2".into();
        p2.duration_seconds = 11;
        store.create_batch(&[
            (p1, ShotJob::new("job1", "s1", false)),
            (p2, ShotJob::new("job2", "s2", false)),
        ]).unwrap();
        approve_local_jobs(&mut store, &["job1", "job2"]);

        let mut too_long = route_request("job2");
        too_long.request.duration_seconds = 11;
        let device = DeviceProfile { ram_mb: Some(4096), vram_mb: None, has_gpu: false, offline_only: true };
        assert!(matches!(
            store.queue_approved_batch(&[route_request("job1"), too_long], &local_registry(), device),
            Err(StoreError::NoEligibleEngine(id)) if id == "job2"
        ));
        assert_eq!(store.list_by_state(ShotJobState::Approved, 10).unwrap().len(), 2);
        assert_eq!(store.list_by_state(ShotJobState::Queued, 10).unwrap().len(), 0);
    }

    #[test]
    fn batch_queue_rejects_route_request_that_does_not_match_packet() {
        let mut store = ShotStore::open_in_memory().unwrap();
        let p = packet();
        store.create(&p, &ShotJob::new("job1", "s1", false)).unwrap();
        approve_local_jobs(&mut store, &["job1"]);
        let mut wrong = route_request("job1");
        wrong.request.modality = crate::engine_registry::EngineModality::ImageToVideo;
        wrong.request.needs_reference_images = true;
        let device = DeviceProfile { ram_mb: Some(4096), vram_mb: None, has_gpu: false, offline_only: true };
        assert!(matches!(
            store.queue_approved_batch(&[wrong], &local_registry(), device),
            Err(StoreError::IdentifierMismatch)
        ));
        assert_eq!(store.load("job1").unwrap().1.state, ShotJobState::Approved);
    }

    #[test]
    fn queueing_rejects_jobs_without_prior_approval() {
        let mut store = ShotStore::open_in_memory().unwrap();
        store.create(&packet(), &ShotJob::new("job1", "s1", false)).unwrap();
        let device = DeviceProfile { ram_mb: Some(4096), vram_mb: None, has_gpu: false, offline_only: true };
        assert!(matches!(
            store.queue_approved_batch(&[route_request("job1")], &local_registry(), device),
            Err(StoreError::InvalidTransition(ShotJobState::Draft, ShotJobState::Queued))
        ));
        assert_eq!(store.load("job1").unwrap().1.state, ShotJobState::Draft);
    }

    #[test]
    fn sqlite_round_trip_and_compare_swap() {
        let mut store=ShotStore::open_in_memory().unwrap();
        let p=packet();
        let mut j=ShotJob::new("job1","s1",false);
        store.create(&p,&j).unwrap();
        j.submit_for_approval().unwrap();
        store.save_job(&j,ShotJobState::Draft).unwrap();
        assert_eq!(store.load("job1").unwrap().1.state,ShotJobState::AwaitingApproval);
        assert!(matches!(store.save_job(&j,ShotJobState::Draft),Err(StoreError::Conflict(_))));
    }

    #[test]
    fn rejects_duplicate_and_mismatched_jobs() {
        let mut store=ShotStore::open_in_memory().unwrap();
        let p=packet();
        let j=ShotJob::new("job1","s1",false);
        store.create(&p,&j).unwrap();
        assert!(matches!(store.create(&p,&j),Err(StoreError::AlreadyExists(_))));
        let wrong=ShotJob::new("job2","other",false);
        assert!(matches!(store.create(&p,&wrong),Err(StoreError::IdentifierMismatch)));
    }

    #[test]
    fn batch_create_is_atomic_and_round_trips_all_jobs() {
        let mut store = ShotStore::open_in_memory().unwrap();
        let mut p1 = packet();
        let mut p2 = packet();
        p1.shot_id = "s1".into();
        p2.shot_id = "s2".into();
        let j1 = ShotJob::new("batch:s1", "s1", false);
        let j2 = ShotJob::new("batch:s2", "s2", false);
        store.create_batch(&[(p1.clone(), j1), (p2.clone(), j2)]).unwrap();
        assert_eq!(store.load("batch:s1").unwrap().0.shot_id, "s1");
        assert_eq!(store.load("batch:s2").unwrap().0.shot_id, "s2");
    }

    #[test]
    fn batch_create_rolls_back_when_one_job_already_exists() {
        let mut store = ShotStore::open_in_memory().unwrap();
        let existing_packet = packet();
        let existing_job = ShotJob::new("existing", "s1", false);
        store.create(&existing_packet, &existing_job).unwrap();

        let mut p2 = packet();
        p2.shot_id = "s2".into();
        let j2 = ShotJob::new("new-job", "s2", false);
        let error = store.create_batch(&[
            (existing_packet, existing_job),
            (p2, j2),
        ]).unwrap_err();
        assert!(matches!(error, StoreError::AlreadyExists(_)));
        assert!(matches!(store.load("new-job"), Err(StoreError::NotFound(_))));
    }

    #[test]
    fn verifies_actual_asset_bytes() {
        let bytes=b"northstar character reference";
        let digest=sha256_bytes(bytes);
        assert!(verify_asset_digest(&digest,bytes));
        assert!(!verify_asset_digest(&digest,b"modified"));
        assert!(!verify_asset_digest("not-a-digest",bytes));
    }
}
