//! Persistent learning and controlled-improvement core.
//! Records outcomes and proposes experiments; it never silently changes models,
//! trains on assets, or invokes external providers.
use chrono::{DateTime, Utc};
use rusqlite::{params, Connection, OptionalExtension};
use serde::{Deserialize, Serialize};
use std::path::Path;
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum LearningError {
    #[error("sqlite: {0}")] Sqlite(#[from] rusqlite::Error),
    #[error("json: {0}")] Json(#[from] serde_json::Error),
    #[error("invalid record: {0}")] Invalid(String),
    #[error("record not found: {0}")] NotFound(String),
    #[error("approval required for {0}")] ApprovalRequired(&'static str),
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct ModelEntry {
    pub id: String,
    pub display_name: String,
    pub revision: String,
    pub provider: String,
    pub tasks: Vec<String>,
    pub runtime: RuntimeKind,
    pub license_id: String,
    pub supports_reference_images: bool,
    pub max_clip_seconds: Option<u32>,
    pub min_ram_mb: Option<u64>,
    pub requires_gpu: bool,
    pub external_processing: bool,
    pub enabled: bool,
}
#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all="snake_case")]
pub enum RuntimeKind { Local, Hosted, WorkflowHost }
impl ModelEntry {
    pub fn validate(&self) -> Result<(), LearningError> {
        for (name, value) in [("id",&self.id),("display_name",&self.display_name),("revision",&self.revision),("provider",&self.provider),("license_id",&self.license_id)] {
            if value.trim().is_empty() { return Err(LearningError::Invalid(format!("{name} is empty"))); }
        }
        if self.external_processing != (self.runtime == RuntimeKind::Hosted) {
            return Err(LearningError::Invalid("external_processing must be true only for hosted models".into()));
        }
        if self.tasks.is_empty() { return Err(LearningError::Invalid("model must declare at least one task".into())); }
        Ok(())
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Experience {
    pub id: String,
    pub project_id: Option<String>,
    pub task_kind: String,
    pub model_id: String,
    pub model_revision: String,
    pub prompt_template: String,
    pub input_fingerprint: String,
    pub output_fingerprint: Option<String>,
    pub output_location: Option<String>,
    pub scores: EvaluationScores,
    pub human_feedback: Option<String>,
    pub failure_reason: Option<String>,
    pub rights_status: String,
    pub created_at: DateTime<Utc>,
}
impl Experience {
    pub fn new(task_kind: impl Into<String>, model_id: impl Into<String>, model_revision: impl Into<String>, input_fingerprint: impl Into<String>) -> Self {
        Self { id: Uuid::new_v4().to_string(), project_id: None, task_kind: task_kind.into(), model_id: model_id.into(),
            model_revision: model_revision.into(), prompt_template: String::new(), input_fingerprint: input_fingerprint.into(),
            output_fingerprint: None, output_location: None, scores: EvaluationScores::default(), human_feedback: None,
            failure_reason: None, rights_status: "unreviewed".into(), created_at: Utc::now() }
    }
    fn validate(&self) -> Result<(), LearningError> {
        for (n,v) in [("task_kind",&self.task_kind),("model_id",&self.model_id),("model_revision",&self.model_revision),("input_fingerprint",&self.input_fingerprint)] {
            if v.trim().is_empty() { return Err(LearningError::Invalid(format!("experience {n} is empty"))); }
        }
        self.scores.validate()
    }
}

/// Per-character continuity feedback. Dataset approval is separate from the
/// generation receipt's training-rights flag; both are required for training use.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct ContinuityFeedback {
    pub id: String,
    pub project_id: String,
    pub shot_id: String,
    pub character_id: String,
    pub model_id: String,
    pub model_revision: String,
    pub clip_sha256: String,
    pub identity_score: u8,
    pub costume_score: u8,
    pub location_score: u8,
    pub motion_score: u8,
    pub evaluator_id: String,
    pub notes: Vec<String>,
    pub training_rights_granted: bool,
    pub dataset_approved: bool,
    pub created_at: DateTime<Utc>,
}
impl ContinuityFeedback {
    fn validate(&self) -> Result<(), LearningError> {
        for (name, value) in [
            ("id", &self.id), ("project_id", &self.project_id), ("shot_id", &self.shot_id),
            ("character_id", &self.character_id), ("model_id", &self.model_id),
            ("model_revision", &self.model_revision), ("evaluator_id", &self.evaluator_id),
        ] {
            if value.trim().is_empty() { return Err(LearningError::Invalid(format!("continuity feedback {name} is empty"))); }
        }
        if self.clip_sha256.len() != 64 || !self.clip_sha256.bytes().all(|b| b.is_ascii_hexdigit()) {
            return Err(LearningError::Invalid("continuity feedback clip digest must be SHA-256".into()));
        }
        if [self.identity_score, self.costume_score, self.location_score, self.motion_score].iter().any(|s| *s > 100) {
            return Err(LearningError::Invalid("continuity feedback scores must be from 0 to 100".into()));
        }
        if self.dataset_approved && !self.training_rights_granted {
            return Err(LearningError::Invalid("dataset approval cannot override missing training rights".into()));
        }
        Ok(())
    }
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Default)]
pub struct EvaluationScores {
    pub instruction_adherence: f32,
    pub identity_consistency: f32,
    pub visual_quality: f32,
    pub motion_quality: f32,
    pub audio_quality: f32,
    pub continuity: f32,
}
impl EvaluationScores {
    pub fn validate(&self) -> Result<(), LearningError> {
        for score in [self.instruction_adherence,self.identity_consistency,self.visual_quality,self.motion_quality,self.audio_quality,self.continuity] {
            if !score.is_finite() || !(0.0..=100.0).contains(&score) {
                return Err(LearningError::Invalid("evaluation scores must be finite values from 0 to 100".into()));
            }
        }
        Ok(())
    }
    pub fn overall(&self) -> f32 {
        (self.instruction_adherence + self.identity_consistency + self.visual_quality + self.motion_quality + self.audio_quality + self.continuity) / 6.0
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Experiment {
    pub id: String,
    pub capability: String,
    pub hypothesis: String,
    pub baseline_model_id: String,
    pub candidate_model_id: String,
    pub baseline_score: f32,
    pub candidate_score: Option<f32>,
    pub sample_count: u32,
    pub status: ExperimentStatus,
    pub approval: ApprovalState,
    pub created_at: DateTime<Utc>,
}
#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all="snake_case")]
pub enum ExperimentStatus { Proposed, Running, Evaluated, Promoted, Rejected }
#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all="snake_case")]
pub enum ApprovalState { NotRequired, Pending, Approved, Denied }

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ImprovementPolicy {
    pub minimum_samples: u32,
    pub minimum_gain_points: u8,
    pub require_human_approval: bool,
}
impl Default for ImprovementPolicy {
    fn default() -> Self { Self { minimum_samples: 5, minimum_gain_points: 3, require_human_approval: true } }
}
impl ImprovementPolicy {
    pub fn may_promote(&self, experiment: &Experiment) -> Result<bool, LearningError> {
        if experiment.status != ExperimentStatus::Evaluated { return Ok(false); }
        if experiment.sample_count < self.minimum_samples { return Ok(false); }
        let candidate = match experiment.candidate_score { Some(v) if v.is_finite() => v, _ => return Ok(false) };
        if candidate < 0.0 || candidate > 100.0 || experiment.baseline_score < 0.0 || experiment.baseline_score > 100.0 {
            return Err(LearningError::Invalid("experiment scores must be from 0 to 100".into()));
        }
        if candidate - experiment.baseline_score < f32::from(self.minimum_gain_points) { return Ok(false); }
        if self.require_human_approval && experiment.approval != ApprovalState::Approved { return Ok(false); }
        Ok(true)
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ExternalActionPolicy { pub approved_for_this_job: bool }
impl ExternalActionPolicy {
    pub fn authorize_hosted_call(&self, model: &ModelEntry) -> Result<(), LearningError> {
        model.validate()?;
        if model.external_processing && !self.approved_for_this_job { return Err(LearningError::ApprovalRequired("external processing")); }
        Ok(())
    }
}

pub struct LearningStore { db: Connection }
impl LearningStore {
    pub fn open(path: impl AsRef<Path>) -> Result<Self, LearningError> {
        let db=Connection::open(path)?;
        db.busy_timeout(std::time::Duration::from_secs(10))?;
        let store=Self{db}; store.initialize()?; Ok(store)
    }
    pub fn open_in_memory() -> Result<Self, LearningError> {
        let store=Self{db:Connection::open_in_memory()?}; store.initialize()?; Ok(store)
    }
    fn initialize(&self) -> Result<(), LearningError> {
        self.db.execute_batch("PRAGMA foreign_keys=ON;
          CREATE TABLE IF NOT EXISTS ns_models(id TEXT PRIMARY KEY, payload TEXT NOT NULL, updated_at TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS ns_experiences(id TEXT PRIMARY KEY, task_kind TEXT NOT NULL, model_id TEXT NOT NULL, created_at TEXT NOT NULL, payload TEXT NOT NULL);
          CREATE INDEX IF NOT EXISTS ns_exp_task_model ON ns_experiences(task_kind,model_id,created_at);
          CREATE TABLE IF NOT EXISTS ns_experiments(id TEXT PRIMARY KEY, capability TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL, payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS ns_continuity_feedback(id TEXT PRIMARY KEY, project_id TEXT NOT NULL, model_id TEXT NOT NULL, created_at TEXT NOT NULL, payload TEXT NOT NULL);
          CREATE INDEX IF NOT EXISTS ns_continuity_project ON ns_continuity_feedback(project_id,created_at);
          CREATE INDEX IF NOT EXISTS ns_continuity_model ON ns_continuity_feedback(model_id,created_at);")?;
        Ok(())
    }
    pub fn register_model(&self, model: &ModelEntry) -> Result<(), LearningError> {
        model.validate()?;
        self.db.execute("INSERT INTO ns_models(id,payload,updated_at) VALUES(?1,?2,?3) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload,updated_at=excluded.updated_at",
            params![model.id,serde_json::to_string(model)?,Utc::now().to_rfc3339()])?;
        Ok(())
    }
    pub fn model(&self, id: &str) -> Result<Option<ModelEntry>, LearningError> {
        let raw: Option<String>=self.db.query_row("SELECT payload FROM ns_models WHERE id=?1",[id],|r|r.get(0)).optional()?;
        raw.map(|v|serde_json::from_str(&v).map_err(LearningError::from)).transpose()
    }
    pub fn models(&self) -> Result<Vec<ModelEntry>, LearningError> {
        let mut stmt=self.db.prepare("SELECT payload FROM ns_models ORDER BY id")?;
        let rows=stmt.query_map([],|r|r.get::<_,String>(0))?;
        rows.map(|r|Ok(serde_json::from_str(&r?)?)).collect()
    }
    pub fn record_experience(&self, experience: &Experience) -> Result<bool, LearningError> {
        experience.validate()?;
        let inserted=self.db.execute("INSERT OR IGNORE INTO ns_experiences(id,task_kind,model_id,created_at,payload) VALUES(?1,?2,?3,?4,?5)",
            params![experience.id,experience.task_kind,experience.model_id,experience.created_at.to_rfc3339(),serde_json::to_string(experience)?])?;
        Ok(inserted==1)
    }
    pub fn experience(&self, id: &str) -> Result<Option<Experience>, LearningError> {
        let raw:Option<String>=self.db.query_row("SELECT payload FROM ns_experiences WHERE id=?1",[id],|r|r.get(0)).optional()?;
        raw.map(|v|serde_json::from_str(&v).map_err(LearningError::from)).transpose()
    }
    pub fn recent_experiences(&self, task_kind: &str, limit: u32) -> Result<Vec<Experience>, LearningError> {
        let mut stmt=self.db.prepare("SELECT payload FROM ns_experiences WHERE task_kind=?1 ORDER BY created_at DESC,id DESC LIMIT ?2")?;
        let rows=stmt.query_map(params![task_kind,limit.min(1000)],|r|r.get::<_,String>(0))?;
        rows.map(|r|Ok(serde_json::from_str(&r?)?)).collect()
    }
    pub fn record_continuity_feedback(&self, feedback: &ContinuityFeedback) -> Result<bool, LearningError> {
        feedback.validate()?;
        let inserted = self.db.execute(
            "INSERT OR IGNORE INTO ns_continuity_feedback(id,project_id,model_id,created_at,payload) VALUES(?1,?2,?3,?4,?5)",
            params![feedback.id, feedback.project_id, feedback.model_id, feedback.created_at.to_rfc3339(), serde_json::to_string(feedback)?],
        )?;
        Ok(inserted == 1)
    }
    pub fn record_continuity_feedback_batch(&mut self, feedback: &[ContinuityFeedback]) -> Result<usize, LearningError> {
        for item in feedback { item.validate()?; }
        let tx = self.db.transaction()?;
        let mut inserted = 0usize;
        for item in feedback {
            inserted += tx.execute(
                "INSERT OR IGNORE INTO ns_continuity_feedback(id,project_id,model_id,created_at,payload) VALUES(?1,?2,?3,?4,?5)",
                params![item.id, item.project_id, item.model_id, item.created_at.to_rfc3339(), serde_json::to_string(item)?],
            )?;
        }
        tx.commit()?;
        Ok(inserted)
    }
    pub fn continuity_feedback_for_project(&self, project_id: &str, limit: u32) -> Result<Vec<ContinuityFeedback>, LearningError> {
        let mut stmt = self.db.prepare("SELECT payload FROM ns_continuity_feedback WHERE project_id=?1 ORDER BY created_at DESC,id DESC LIMIT ?2")?;
        let rows = stmt.query_map(params![project_id, limit.min(1000)], |r| r.get::<_, String>(0))?;
        rows.map(|r| Ok(serde_json::from_str(&r?)?)).collect()
    }
    /// Only feedback with both generation training rights and a separate explicit
    /// dataset approval is returned to a future training-data builder.
    pub fn approved_continuity_feedback(&self, model_id: &str, limit: u32) -> Result<Vec<ContinuityFeedback>, LearningError> {
        let mut stmt = self.db.prepare("SELECT payload FROM ns_continuity_feedback WHERE model_id=?1 ORDER BY created_at DESC,id DESC")?;
        let rows = stmt.query_map([model_id], |r| r.get::<_, String>(0))?;
        if limit == 0 { return Ok(Vec::new()); }
        let mut approved = Vec::new();
        for row in rows {
            let feedback: ContinuityFeedback = serde_json::from_str(&row?)?;
            if feedback.training_rights_granted && feedback.dataset_approved {
                approved.push(feedback);
                if approved.len() >= limit.min(1000) as usize { break; }
            }
        }
        Ok(approved)
    }
    pub fn set_continuity_dataset_approval(&self, id: &str, approved: bool) -> Result<(), LearningError> {
        let raw: Option<String> = self.db.query_row("SELECT payload FROM ns_continuity_feedback WHERE id=?1", [id], |r| r.get(0)).optional()?;
        let mut feedback: ContinuityFeedback = serde_json::from_str(&raw.ok_or_else(|| LearningError::NotFound(id.into()))?)?;
        if approved && !feedback.training_rights_granted {
            return Err(LearningError::Invalid("training rights have not been granted for this clip".into()));
        }
        feedback.dataset_approved = approved;
        self.db.execute("UPDATE ns_continuity_feedback SET payload=?1 WHERE id=?2", params![serde_json::to_string(&feedback)?, id])?;
        Ok(())
    }

    pub fn propose_experiment(&self, mut experiment: Experiment) -> Result<Experiment, LearningError> {
        if experiment.id.trim().is_empty() { experiment.id=Uuid::new_v4().to_string(); }
        if experiment.capability.trim().is_empty() || experiment.hypothesis.trim().is_empty() || experiment.baseline_model_id.trim().is_empty() || experiment.candidate_model_id.trim().is_empty() {
            return Err(LearningError::Invalid("experiment capability, hypothesis and model IDs are required".into()));
        }
        if !experiment.baseline_score.is_finite() || !(0.0..=100.0).contains(&experiment.baseline_score) { return Err(LearningError::Invalid("baseline score must be from 0 to 100".into())); }
        experiment.status=ExperimentStatus::Proposed;
        experiment.approval=if experiment.approval==ApprovalState::Approved { ApprovalState::Approved } else { ApprovalState::Pending };
        self.db.execute("INSERT INTO ns_experiments(id,capability,status,created_at,payload) VALUES(?1,?2,?3,?4,?5)",
            params![experiment.id,experiment.capability,format!("{:?}",experiment.status),experiment.created_at.to_rfc3339(),serde_json::to_string(&experiment)?])?;
        Ok(experiment)
    }
    pub fn update_experiment(&self, experiment: &Experiment) -> Result<(), LearningError> {
        self.db.execute("UPDATE ns_experiments SET status=?1,payload=?2 WHERE id=?3",
            params![format!("{:?}",experiment.status),serde_json::to_string(experiment)?,experiment.id])?;
        Ok(())
    }
    pub fn experiment(&self, id: &str) -> Result<Option<Experiment>, LearningError> {
        let raw:Option<String>=self.db.query_row("SELECT payload FROM ns_experiments WHERE id=?1",[id],|r|r.get(0)).optional()?;
        raw.map(|v|serde_json::from_str(&v).map_err(LearningError::from)).transpose()
    }
    pub fn promote_if_approved(&self, experiment: &mut Experiment, policy: ImprovementPolicy) -> Result<bool, LearningError> {
        if !policy.may_promote(experiment)? { return Ok(false); }
        experiment.status=ExperimentStatus::Promoted;
        self.update_experiment(experiment)?;
        Ok(true)
    }
}

#[cfg(test)]
mod tests {
 use super::*;
 fn model() -> ModelEntry { ModelEntry{id:"agnes-video".into(),display_name:"Agnes Video".into(),revision:"2.5".into(),provider:"Agnes".into(),tasks:vec!["text_to_video".into()],runtime:RuntimeKind::Hosted,license_id:"provider-terms-review-required".into(),supports_reference_images:true,max_clip_seconds:Some(12),min_ram_mb:None,requires_gpu:false,external_processing:true,enabled:true} }
 fn exp() -> Experiment { Experiment{id:"exp-1".into(),capability:"character_consistency".into(),hypothesis:"Reference packet improves identity score".into(),baseline_model_id:"baseline".into(),candidate_model_id:"candidate".into(),baseline_score:70.0,candidate_score:Some(78.0),sample_count:10,status:ExperimentStatus::Evaluated,approval:ApprovalState::Approved,created_at:Utc::now()} }
 fn feedback(rights: bool) -> ContinuityFeedback {
  ContinuityFeedback { id: if rights { "feedback-rights".into() } else { "feedback-no-rights".into() },
   project_id:"project-1".into(), shot_id:"shot-1".into(), character_id:"character-1".into(),
   model_id:"local-model".into(), model_revision:"rev-1".into(), clip_sha256:"a".repeat(64),
   identity_score:95,costume_score:92,location_score:98,motion_score:90,evaluator_id:"human-review-v1".into(),
   notes:vec!["Identity stable".into()],training_rights_granted:rights,dataset_approved:false,created_at:Utc::now() }
 }
 #[test] fn continuity_feedback_is_idempotent_and_requires_two_training_gates() {
  let store=LearningStore::open_in_memory().unwrap();
  let no_rights=feedback(false);
  assert!(store.record_continuity_feedback(&no_rights).unwrap());
  assert!(!store.record_continuity_feedback(&no_rights).unwrap());
  assert!(store.set_continuity_dataset_approval(&no_rights.id,true).is_err());
  let with_rights=feedback(true);
  assert!(store.record_continuity_feedback(&with_rights).unwrap());
  assert!(store.approved_continuity_feedback("local-model",10).unwrap().is_empty());
  store.set_continuity_dataset_approval(&with_rights.id,true).unwrap();
  let eligible=store.approved_continuity_feedback("local-model",10).unwrap();
  assert_eq!(eligible.len(),1);
  assert_eq!(eligible[0].id,with_rights.id);
  assert_eq!(store.continuity_feedback_for_project("project-1",10).unwrap().len(),2);
 }
 #[test] fn continuity_feedback_rejects_bad_digest_and_scores() {
  let store=LearningStore::open_in_memory().unwrap();
  let mut bad=feedback(true); bad.clip_sha256="not-a-digest".into();
  assert!(store.record_continuity_feedback(&bad).is_err());
  let mut bad=feedback(true); bad.identity_score=101;
  assert!(store.record_continuity_feedback(&bad).is_err());
 }
 #[test] fn registry_round_trip() { let s=LearningStore::open_in_memory().unwrap(); s.register_model(&model()).unwrap(); assert_eq!(s.model("agnes-video").unwrap().unwrap(),model()); }
 #[test] fn experience_is_persistent_and_idempotent() { let s=LearningStore::open_in_memory().unwrap(); let e=Experience::new("video","wan","2.2","sha256:input"); assert!(s.record_experience(&e).unwrap()); assert!(!s.record_experience(&e).unwrap()); assert_eq!(s.experience(&e.id).unwrap().unwrap(),e); }
 #[test] fn hosted_model_requires_job_approval() { let m=model(); assert!(ExternalActionPolicy{approved_for_this_job:false}.authorize_hosted_call(&m).is_err()); assert!(ExternalActionPolicy{approved_for_this_job:true}.authorize_hosted_call(&m).is_ok()); }
 #[test] fn no_automatic_promotion_without_human_approval() { let mut e=exp(); e.approval=ApprovalState::Pending; assert!(!ImprovementPolicy::default().may_promote(&e).unwrap()); }
 #[test] fn promotion_requires_minimum_samples_and_gain() { let mut e=exp(); let p=ImprovementPolicy::default(); assert!(p.may_promote(&e).unwrap()); e.sample_count=2; assert!(!p.may_promote(&e).unwrap()); e.sample_count=10; e.candidate_score=Some(71.0); assert!(!p.may_promote(&e).unwrap()); }
 #[test] fn invalid_scores_are_rejected() { let mut e=Experience::new("video","model","rev","hash"); e.scores.visual_quality=101.0; assert!(e.validate().is_err()); }
 #[test] fn invalid_hosted_flag_is_rejected() { let mut m=model(); m.external_processing=false; assert!(m.validate().is_err()); }
}
