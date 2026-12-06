//! Rights-aware dataset capture for learning from Northstar's real production results.
//! Model outputs are not automatically treated as ground truth. A sample enters
//! a training snapshot only after explicit training rights, human review and a
//! minimum quality score. Train/validation/test splits are source-group disjoint.

use chrono::{DateTime, Utc};
use rusqlite::{params, Connection, OptionalExtension};
use serde::{Deserialize, Serialize};
use std::path::Path;
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum DatasetError {
    #[error("sqlite: {0}")]
    Sqlite(#[from] rusqlite::Error),
    #[error("json: {0}")]
    Json(#[from] serde_json::Error),
    #[error("invalid dataset example: {0}")]
    Invalid(String),
    #[error("source group appears in more than one split: {0}")]
    SplitLeakage(String),
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq, Hash)]
#[serde(rename_all = "snake_case")]
pub enum Modality { Text, Image, Video, Audio, Speech, Motion, Multimodal }

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq, Hash)]
#[serde(rename_all = "snake_case")]
pub enum DatasetSplit { Train, Validation, Test }

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq, Hash)]
#[serde(rename_all = "snake_case")]
pub enum DataOrigin { ModelGenerated, UserProvided, PublicDataset, Synthetic }

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct DatasetExample {
    pub id: String,
    pub modality: Modality,
    pub task: String,
    pub model_id: String,
    pub model_revision: String,
    pub input_fingerprint: String,
    pub output_fingerprint: String,
    pub input_location: Option<String>,
    pub output_location: String,
    /// Stable source/project group. All samples from one source stay in one split.
    pub source_group_id: String,
    pub origin: DataOrigin,
    pub license_id: String,
    pub training_rights_granted: bool,
    pub human_reviewed: bool,
    pub quality_score: Option<u8>,
    pub split: DatasetSplit,
    pub created_at: DateTime<Utc>,
}

impl DatasetExample {
    pub fn new(
        modality: Modality,
        task: impl Into<String>,
        model_id: impl Into<String>,
        model_revision: impl Into<String>,
        input_fingerprint: impl Into<String>,
        output_fingerprint: impl Into<String>,
        output_location: impl Into<String>,
        source_group_id: impl Into<String>,
        license_id: impl Into<String>,
        origin: DataOrigin,
    ) -> Self {
        Self {
            id: Uuid::new_v4().to_string(), modality, task: task.into(),
            model_id: model_id.into(), model_revision: model_revision.into(),
            input_fingerprint: input_fingerprint.into(), output_fingerprint: output_fingerprint.into(),
            input_location: None, output_location: output_location.into(),
            source_group_id: source_group_id.into(), origin, license_id: license_id.into(),
            training_rights_granted: false, human_reviewed: false, quality_score: None,
            split: DatasetSplit::Train, created_at: Utc::now(),
        }
    }

    pub fn eligible_for_training(&self, minimum_quality: u8) -> bool {
        self.training_rights_granted
            && self.human_reviewed
            && self.quality_score.is_some_and(|score| score >= minimum_quality && score <= 100)
    }

    pub fn validate(&self) -> Result<(), DatasetError> {
        for (name, value) in [
            ("id", &self.id), ("task", &self.task), ("model_id", &self.model_id),
            ("model_revision", &self.model_revision), ("source_group_id", &self.source_group_id),
            ("license_id", &self.license_id), ("output_location", &self.output_location),
        ] {
            if value.trim().is_empty() {
                return Err(DatasetError::Invalid(format!("{name} is empty")));
            }
        }
        for (name, digest) in [
            ("input_fingerprint", &self.input_fingerprint),
            ("output_fingerprint", &self.output_fingerprint),
        ] {
            if digest.len() != 64 || !digest.bytes().all(|b| b.is_ascii_hexdigit()) {
                return Err(DatasetError::Invalid(format!("{name} must be a SHA-256 hex digest")));
            }
        }
        if self.quality_score.is_some_and(|score| score > 100) {
            return Err(DatasetError::Invalid("quality_score must be between 0 and 100".into()));
        }
        if self.eligible_for_training(80) && self.license_id.trim().is_empty() {
            return Err(DatasetError::Invalid("training example requires a reviewed license identifier".into()));
        }
        Ok(())
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct TrainingSnapshot {
    pub modality: Modality,
    pub train: Vec<DatasetExample>,
    pub validation: Vec<DatasetExample>,
    pub test: Vec<DatasetExample>,
}
impl TrainingSnapshot {
    pub fn is_ready(&self) -> bool {
        self.train.len() >= 20 && self.validation.len() >= 5 && self.test.len() >= 5
    }
}

pub struct DatasetStore { db: Connection }
impl DatasetStore {
    pub fn open(path: impl AsRef<Path>) -> Result<Self, DatasetError> {
        let db = Connection::open(path)?;
        db.busy_timeout(std::time::Duration::from_secs(10))?;
        let store = Self { db };
        store.initialize()?;
        Ok(store)
    }

    pub fn open_in_memory() -> Result<Self, DatasetError> {
        let store = Self { db: Connection::open_in_memory()? };
        store.initialize()?;
        Ok(store)
    }

    fn initialize(&self) -> Result<(), DatasetError> {
        self.db.execute_batch(
            "PRAGMA foreign_keys=ON;
             CREATE TABLE IF NOT EXISTS ns_dataset_examples(
               id TEXT PRIMARY KEY,
               modality TEXT NOT NULL,
               source_group_id TEXT NOT NULL,
               split TEXT NOT NULL,
               created_at TEXT NOT NULL,
               payload TEXT NOT NULL
             );
             CREATE INDEX IF NOT EXISTS ns_dataset_modality_split
               ON ns_dataset_examples(modality,split,created_at);"
        )?;
        Ok(())
    }

    /// Idempotently record an outcome. It is captured immediately, but remains
    /// ineligible for training until rights and review fields are explicitly set.
    pub fn record(&self, example: &DatasetExample) -> Result<bool, DatasetError> {
        example.validate()?;
        let inserted = self.db.execute(
            "INSERT OR IGNORE INTO ns_dataset_examples(id,modality,source_group_id,split,created_at,payload)
             VALUES(?1,?2,?3,?4,?5,?6)",
            params![
                example.id,
                serde_json::to_string(&example.modality)?,
                example.source_group_id,
                serde_json::to_string(&example.split)?,
                example.created_at.to_rfc3339(),
                serde_json::to_string(example)?
            ],
        )?;
        Ok(inserted == 1)
    }

    pub fn get(&self, id: &str) -> Result<Option<DatasetExample>, DatasetError> {
        let raw: Option<String> = self.db.query_row(
            "SELECT payload FROM ns_dataset_examples WHERE id=?1", [id], |row| row.get(0)
        ).optional()?;
        raw.map(|value| serde_json::from_str(&value).map_err(DatasetError::from)).transpose()
    }

    pub fn update_review(
        &self,
        id: &str,
        training_rights_granted: bool,
        human_reviewed: bool,
        quality_score: Option<u8>,
        split: DatasetSplit,
    ) -> Result<DatasetExample, DatasetError> {
        let mut example = self.get(id)?.ok_or_else(|| DatasetError::Invalid(format!("example not found: {id}")))?;
        example.training_rights_granted = training_rights_granted;
        example.human_reviewed = human_reviewed;
        example.quality_score = quality_score;
        example.split = split;
        example.validate()?;
        self.db.execute(
            "UPDATE ns_dataset_examples SET split=?2,payload=?3 WHERE id=?1",
            params![id, serde_json::to_string(&example.split)?, serde_json::to_string(&example)?],
        )?;
        Ok(example)
    }

    pub fn examples(&self, modality: Modality) -> Result<Vec<DatasetExample>, DatasetError> {
        let mut statement = self.db.prepare(
            "SELECT payload FROM ns_dataset_examples WHERE modality=?1 ORDER BY created_at,id"
        )?;
        let rows = statement.query_map([serde_json::to_string(&modality)?], |row| row.get::<_, String>(0))?;
        rows.map(|row| Ok(serde_json::from_str(&row?)?)).collect()
    }

    /// Returns both preferred and rejected reviewed examples for preference
    /// learning. Rights are still mandatory; low scores are useful negatives.
    pub fn preference_examples(&self, modality: Modality) -> Result<Vec<DatasetExample>, DatasetError> {
        Ok(self.examples(modality)?.into_iter()
            .filter(|example| example.training_rights_granted
                && example.human_reviewed
                && example.quality_score.is_some())
            .collect())
    }

    /// Builds a source-disjoint snapshot. No unreviewed or rights-uncleared
    /// output can leak into a trainer's input manifest.
    pub fn training_snapshot(
        &self,
        modality: Modality,
        minimum_quality: u8,
    ) -> Result<TrainingSnapshot, DatasetError> {
        if minimum_quality > 100 {
            return Err(DatasetError::Invalid("minimum quality must be 0..=100".into()));
        }
        let eligible: Vec<_> = self.examples(modality)?.into_iter()
            .filter(|example| example.eligible_for_training(minimum_quality))
            .collect();

        let mut group_splits = std::collections::HashMap::<String, DatasetSplit>::new();
        for example in &eligible {
            if let Some(previous) = group_splits.insert(example.source_group_id.clone(), example.split) {
                if previous != example.split {
                    return Err(DatasetError::SplitLeakage(example.source_group_id.clone()));
                }
            }
        }

        let mut snapshot = TrainingSnapshot { modality, train: vec![], validation: vec![], test: vec![] };
        for example in eligible {
            match example.split {
                DatasetSplit::Train => snapshot.train.push(example),
                DatasetSplit::Validation => snapshot.validation.push(example),
                DatasetSplit::Test => snapshot.test.push(example),
            }
        }
        Ok(snapshot)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample(group: &str, split: DatasetSplit) -> DatasetExample {
        let mut item = DatasetExample::new(
            Modality::Video, "image_to_video", "northstar-video-small", "0.1",
            "a".repeat(64), "b".repeat(64), "/local/output.mp4", group,
            "approved-source-license", DataOrigin::ModelGenerated,
        );
        item.training_rights_granted = true;
        item.human_reviewed = true;
        item.quality_score = Some(92);
        item.split = split;
        item
    }

    #[test]
    fn generated_result_is_captured_but_not_training_eligible_by_default() {
        let mut item = sample("project-a", DatasetSplit::Train);
        item.training_rights_granted = false;
        let store = DatasetStore::open_in_memory().unwrap();
        store.record(&item).unwrap();
        assert!(store.training_snapshot(Modality::Video, 80).unwrap().train.is_empty());
    }

    #[test]
    fn reviewed_rights_cleared_results_enter_their_modality_snapshot() {
        let store = DatasetStore::open_in_memory().unwrap();
        let item = sample("project-a", DatasetSplit::Train);
        assert!(store.record(&item).unwrap());
        assert!(!store.record(&item).unwrap());
        let snapshot = store.training_snapshot(Modality::Video, 80).unwrap();
        assert_eq!(snapshot.train.len(), 1);
        assert!(!snapshot.is_ready());
    }

    #[test]
    fn source_groups_cannot_leak_across_splits() {
        let store = DatasetStore::open_in_memory().unwrap();
        store.record(&sample("same-project", DatasetSplit::Train)).unwrap();
        let mut other = sample("same-project", DatasetSplit::Test);
        other.id = Uuid::new_v4().to_string();
        assert!(store.record(&other).is_ok());
        assert!(matches!(
            store.training_snapshot(Modality::Video, 80),
            Err(DatasetError::SplitLeakage(_))
        ));
    }

    #[test]
    fn preference_dataset_keeps_reviewed_negative_examples() {
        let store = DatasetStore::open_in_memory().unwrap();
        let mut rejected = sample("project-rejected", DatasetSplit::Train);
        rejected.quality_score = Some(25);
        store.record(&rejected).unwrap();
        let preference = store.preference_examples(Modality::Video).unwrap();
        assert_eq!(preference.len(), 1);
        assert!(!preference[0].eligible_for_training(80));
    }

    #[test]
    fn rights_cannot_be_granted_by_quality_score_alone() {
        let mut item = sample("project-b", DatasetSplit::Train);
        item.training_rights_granted = false;
        assert!(!item.eligible_for_training(80));
    }
}
