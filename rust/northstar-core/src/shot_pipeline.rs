//! Validated per-shot generation packets and approval-gated job lifecycle.
use crate::story::StoryProject;
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet};
use thiserror::Error;

/// A compiled story timeline paired with immutable per-shot generation packets.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct LongFormShotBatch {
    pub timeline: crate::longform::LongFormTimeline,
    pub packets: Vec<ShotPacket>,
}

#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum LongFormBatchError {
    #[error("long-form timeline invalid: {0}")]
    Timeline(#[from] crate::longform::LongFormError),
    #[error("shot packet invalid: {0}")]
    Packet(#[from] PacketError),
}

/// Compile a complete story in narrative order and build packets in that same order.
/// This is a local planning operation; it does not invoke a video provider.
pub fn build_longform_shot_batch(
    project: &StoryProject,
    manifest: &[AssetRecord],
    negative_prompt: Option<String>,
) -> Result<LongFormShotBatch, LongFormBatchError> {
    let timeline = crate::longform::LongFormTimeline::compile(project)?;
    let mut packets = Vec::with_capacity(timeline.shots.len());
    for timeline_shot in &timeline.shots {
        packets.push(ShotPacket::build(
            project,
            &timeline_shot.shot_id,
            manifest,
            negative_prompt.clone(),
        )?);
    }
    Ok(LongFormShotBatch { timeline, packets })
}

/// Persist every shot in a compiled long-form batch as a Draft job in one
/// SQLite transaction. Approval and queueing remain separate explicit steps.
pub fn persist_longform_shot_batch(
    store: &mut crate::shot_store::ShotStore,
    batch: &LongFormShotBatch,
    job_id_prefix: &str,
    hosted: bool,
) -> Result<Vec<ShotJob>, crate::shot_store::StoreError> {
    if job_id_prefix.trim().is_empty()
        || batch.packets.is_empty()
        || batch.timeline.schema_version != crate::longform::LONGFORM_SCHEMA_VERSION
        || batch.timeline.shots.len() != batch.packets.len()
        || batch.timeline.project_id.trim().is_empty()
        || batch.timeline.duration_delta_seconds
            != i64::from(batch.timeline.actual_planned_duration_seconds)
                - i64::from(batch.timeline.target_duration_seconds)
    {
        return Err(crate::shot_store::StoreError::IdentifierMismatch);
    }
    let mut expected_start = 0u32;
    for (index, (timeline_shot, packet)) in batch.timeline.shots.iter()
        .zip(batch.packets.iter()).enumerate()
    {
        let expected_end = expected_start.checked_add(u32::from(timeline_shot.duration_seconds))
            .ok_or(crate::shot_store::StoreError::IdentifierMismatch)?;
        if timeline_shot.sequence_index != (index as u32).saturating_add(1)
            || timeline_shot.start_seconds != expected_start
            || timeline_shot.end_seconds != expected_end
            || timeline_shot.duration_seconds != packet.duration_seconds
            || timeline_shot.shot_id != packet.shot_id
            || timeline_shot.scene_id != packet.scene_id
            || timeline_shot.predecessor_shot_id != packet.predecessor_shot_id
            || packet.project_id != batch.timeline.project_id
        {
            return Err(crate::shot_store::StoreError::IdentifierMismatch);
        }
        expected_start = expected_end;
    }
    if expected_start != batch.timeline.actual_planned_duration_seconds {
        return Err(crate::shot_store::StoreError::IdentifierMismatch);
    }
    let mut entries = Vec::with_capacity(batch.packets.len());
    let mut jobs = Vec::with_capacity(batch.packets.len());
    for packet in &batch.packets {
        let job = ShotJob::new(
            format!("{job_id_prefix}:{}", packet.shot_id),
            packet.shot_id.clone(),
            hosted,
        );
        entries.push((packet.clone(), job.clone()));
        jobs.push(job);
    }
    store.create_batch(&entries)?;
    Ok(jobs)
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct AssetRecord {
    pub asset_id: String,
    pub sha256: String,
    pub local_uri: String,
    pub rights_reviewed: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CharacterPacket {
    pub character_id: String,
    pub canonical_name: String,
    pub immutable_identity: String,
    pub age_description: String,
    pub physical_traits: BTreeMap<String, String>,
    pub personality_traits: Vec<String>,
    pub voice_profile: Option<String>,
    pub costume_id: String,
    pub costume_description: String,
    pub reference_asset_ids: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ShotPacket {
    pub schema_version: u16,
    pub project_id: String,
    pub project_title: String,
    pub scene_id: String,
    pub scene_title: String,
    pub shot_id: String,
    pub shot_order: u32,
    pub prompt: String,
    pub negative_prompt: Option<String>,
    pub duration_seconds: u16,
    pub aspect_ratio: String,
    pub location_id: String,
    pub location_description: String,
    pub continuity_rules: Vec<String>,
    pub continuity_notes: Vec<String>,
    pub predecessor_shot_id: Option<String>,
    pub characters: Vec<CharacterPacket>,
    pub assets: Vec<AssetRecord>,
    pub required_engine_capabilities: Vec<String>,
}

#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum PacketError {
    #[error("story project invalid: {0}")]
    Story(String),
    #[error("shot not found: {0}")]
    ShotNotFound(String),
    #[error("scene not found: {0}")]
    SceneNotFound(String),
    #[error("character not found: {0}")]
    CharacterNotFound(String),
    #[error("costume not found: {0}")]
    CostumeNotFound(String),
    #[error("asset missing from manifest: {0}")]
    MissingAsset(String),
    #[error("asset checksum mismatch: {0}")]
    AssetChecksumMismatch(String),
    #[error("asset rights are not reviewed: {0}")]
    RightsNotReviewed(String),
    #[error("asset location is empty: {0}")]
    EmptyAssetLocation(String),
    #[error("asset digest does not match the character bible: {0}")]
    ExpectedDigestMismatch(String),
}

impl ShotPacket {
    /// Creates a complete immutable input packet. No provider is contacted.
    pub fn build(project: &StoryProject, shot_id: &str, manifest: &[AssetRecord], negative_prompt: Option<String>) -> Result<Self, PacketError> {
        project.validate().map_err(|e| PacketError::Story(e.to_string()))?;
        let shot = project.shots.iter().find(|s| s.shot_id == shot_id)
            .ok_or_else(|| PacketError::ShotNotFound(shot_id.to_string()))?;
        let scene = project.scenes.iter().find(|s| s.scene_id == shot.scene_id)
            .ok_or_else(|| PacketError::SceneNotFound(shot.scene_id.clone()))?;
        let location = project.locations.iter().find(|l| l.location_id == shot.location_id)
            .ok_or_else(|| PacketError::Story(format!("location {} missing", shot.location_id)))?;

        let mut required: BTreeSet<String> = shot.required_reference_asset_ids.iter().cloned().collect();
        let mut expected_digests: BTreeMap<String, String> = BTreeMap::new();
        required.extend(location.reference_asset_ids.iter().cloned());
        let mut characters = Vec::new();
        for character_id in &shot.character_ids {
            let character = project.characters.iter().find(|c| &c.character_id == character_id)
                .ok_or_else(|| PacketError::CharacterNotFound(character_id.clone()))?;
            let costume_id = shot.costume_by_character.get(character_id)
                .ok_or_else(|| PacketError::Story(format!("costume assignment missing for {character_id}")))?;
            let costume = project.costumes.iter().find(|c| &c.costume_id == costume_id)
                .ok_or_else(|| PacketError::CostumeNotFound(costume_id.clone()))?;
            let approved_refs: Vec<String> = character.references.iter().filter(|r| r.approved).map(|r| r.asset_id.clone()).collect();
            for reference in character.references.iter().filter(|r| r.approved) {
                expected_digests.insert(reference.asset_id.clone(), reference.asset_sha256.to_ascii_lowercase());
            }
            required.extend(approved_refs.iter().cloned());
            required.extend(costume.reference_asset_ids.iter().cloned());
            characters.push(CharacterPacket {
                character_id: character.character_id.clone(), canonical_name: character.canonical_name.clone(),
                immutable_identity: character.immutable_identity.clone(), age_description: character.age_description.clone(),
                physical_traits: character.physical_traits.clone(), personality_traits: character.personality_traits.clone(),
                voice_profile: character.voice_profile.clone(), costume_id: costume.costume_id.clone(),
                costume_description: costume.description.clone(), reference_asset_ids: approved_refs,
            });
        }
        let mut by_id: BTreeMap<&str, &AssetRecord> = BTreeMap::new();
        for asset in manifest {
            if by_id.insert(asset.asset_id.as_str(), asset).is_some() {
                return Err(PacketError::Story(format!("duplicate asset manifest entry: {}", asset.asset_id)));
            }
        }
        let mut assets = Vec::new();
        for id in required {
            let asset = by_id.get(id.as_str()).ok_or_else(|| PacketError::MissingAsset(id.clone()))?;
            if !is_sha256(&asset.sha256) { return Err(PacketError::AssetChecksumMismatch(id)); }
            if expected_digests.get(&id).is_some_and(|expected| expected != &asset.sha256.to_ascii_lowercase()) {
                return Err(PacketError::ExpectedDigestMismatch(id));
            }
            if asset.local_uri.trim().is_empty() { return Err(PacketError::EmptyAssetLocation(id)); }
            if !asset.rights_reviewed { return Err(PacketError::RightsNotReviewed(id)); }
            assets.push((**asset).clone());
        }
        Ok(Self {
            schema_version: 1, project_id: project.project_id.clone(), project_title: project.title.clone(),
            scene_id: scene.scene_id.clone(), scene_title: scene.title.clone(), shot_id: shot.shot_id.clone(),
            shot_order: shot.order, prompt: shot.prompt.clone(), negative_prompt, duration_seconds: shot.duration_seconds,
            aspect_ratio: shot.target_aspect_ratio.clone(), location_id: location.location_id.clone(),
            location_description: location.visual_description.clone(), continuity_rules: project.continuity_rules.clone(),
            continuity_notes: shot.continuity_notes.clone(), predecessor_shot_id: shot.previous_shot_id.clone(),
            characters, assets, required_engine_capabilities: vec!["image_to_video".into(), "reference_images".into()],
        })
    }
}

fn is_sha256(value: &str) -> bool {
    value.len() == 64 && value.bytes().all(|b| b.is_ascii_hexdigit())
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ShotJobState { Draft, AwaitingApproval, Approved, Queued, Running, Succeeded, Failed, Cancelled }

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct JobApprovals {
    pub generation: bool,
    pub license: bool,
    pub hosted_processing: bool,
    pub cost: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ShotJob {
    pub job_id: String,
    pub shot_id: String,
    pub state: ShotJobState,
    pub engine_id: Option<String>,
    pub hosted: bool,
    pub approvals: JobApprovals,
    pub output_uri: Option<String>,
    pub output_sha256: Option<String>,
    pub failure_reason: Option<String>,
}

#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum JobError {
    #[error("invalid job transition from {from:?} to {to:?}")]
    InvalidTransition { from: ShotJobState, to: ShotJobState },
    #[error("job has no selected engine")]
    NoEngine,
    #[error("engine is not installed or available")]
    EngineUnavailable,
    #[error("generation approval required")]
    GenerationApprovalRequired,
    #[error("license review approval required")]
    LicenseApprovalRequired,
    #[error("hosted processing approval required for this job")]
    HostedApprovalRequired,
    #[error("cost approval required for this job")]
    CostApprovalRequired,
    #[error("successful job requires a verified output receipt")]
    OutputReceiptRequired,
}

impl ShotJob {
    pub fn new(job_id: impl Into<String>, shot_id: impl Into<String>, hosted: bool) -> Self {
        Self { job_id: job_id.into(), shot_id: shot_id.into(), state: ShotJobState::Draft,
            engine_id: None, hosted, approvals: JobApprovals { generation:false, license:false, hosted_processing:false, cost:false },
            output_uri:None, output_sha256:None, failure_reason:None }
    }
    pub fn submit_for_approval(&mut self) -> Result<(), JobError> {
        self.transition(ShotJobState::AwaitingApproval)
    }
    pub fn approve(&mut self, approvals: JobApprovals) -> Result<(), JobError> {
        if self.state != ShotJobState::AwaitingApproval {
            return Err(JobError::InvalidTransition { from:self.state, to:ShotJobState::Approved });
        }
        if !approvals.generation { return Err(JobError::GenerationApprovalRequired); }
        if !approvals.license { return Err(JobError::LicenseApprovalRequired); }
        if self.hosted && !approvals.hosted_processing { return Err(JobError::HostedApprovalRequired); }
        if self.hosted && !approvals.cost { return Err(JobError::CostApprovalRequired); }
        self.approvals=approvals;
        self.transition(ShotJobState::Approved)
    }
    pub fn queue(&mut self, engine_id: impl Into<String>, engine_installed_and_eligible: bool) -> Result<(), JobError> {
        if self.state != ShotJobState::Approved {
            return Err(JobError::InvalidTransition { from:self.state, to:ShotJobState::Queued });
        }
        if !engine_installed_and_eligible { return Err(JobError::EngineUnavailable); }
        let id=engine_id.into();
        if id.trim().is_empty() { return Err(JobError::NoEngine); }
        self.engine_id=Some(id);
        self.transition(ShotJobState::Queued)
    }
    pub fn start(&mut self) -> Result<(), JobError> {
        if self.engine_id.is_none() { return Err(JobError::NoEngine); }
        self.transition(ShotJobState::Running)
    }
    pub fn succeed(&mut self, output_uri: String, sha256: String) -> Result<(), JobError> {
        if output_uri.trim().is_empty() || !is_sha256(&sha256) { return Err(JobError::OutputReceiptRequired); }
        self.output_uri=Some(output_uri); self.output_sha256=Some(sha256);
        self.transition(ShotJobState::Succeeded)
    }
    pub fn fail(&mut self, reason: impl Into<String>) -> Result<(), JobError> {
        self.failure_reason=Some(reason.into()); self.transition(ShotJobState::Failed)
    }
    pub fn cancel(&mut self) -> Result<(), JobError> { self.transition(ShotJobState::Cancelled) }
    fn transition(&mut self, to: ShotJobState) -> Result<(), JobError> {
        use ShotJobState::*;
        let valid=matches!((self.state,to),
            (Draft,AwaitingApproval)|(AwaitingApproval,Approved)|(Approved,Queued)|(Queued,Running)|
            (Running,Succeeded)|(Running,Failed)|(Draft,Cancelled)|(AwaitingApproval,Cancelled)|
            (Approved,Cancelled)|(Queued,Cancelled)|(Running,Cancelled)|(Failed,Queued));
        if !valid { return Err(JobError::InvalidTransition { from:self.state,to }); }
        self.state=to; Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn packet_for_test(id: &str, order: u32) -> ShotPacket {
        ShotPacket {
            schema_version: 1, project_id: "p1".into(), project_title: "Pilot".into(),
            scene_id: "scene1".into(), scene_title: "Arrival".into(), shot_id: id.into(),
            shot_order: order, prompt: "A character enters".into(), negative_prompt: None,
            duration_seconds: 5, aspect_ratio: "16:9".into(), location_id: "loc1".into(),
            location_description: "Cafe".into(), continuity_rules: vec![],
            continuity_notes: vec![], predecessor_shot_id: None, characters: vec![],
            assets: vec![], required_engine_capabilities: vec![],
        }
    }

    #[test]
    fn longform_batch_persists_all_draft_jobs_in_order() {
        let p1 = packet_for_test("s1", 1);
        let mut p2 = packet_for_test("s2", 2);
        p2.predecessor_shot_id = Some("s1".into());
        let batch = LongFormShotBatch {
            timeline: crate::longform::LongFormTimeline {
                schema_version: 1, project_id: "p1".into(), project_title: "Pilot".into(),
                target_duration_seconds: 10, actual_planned_duration_seconds: 10,
                duration_delta_seconds: 0,
                shots: vec![
                    crate::longform::TimelineShot { scene_id: "scene1".into(), shot_id: "s1".into(),
                        sequence_index: 1, start_seconds: 0, end_seconds: 5, duration_seconds: 5,
                        predecessor_shot_id: None },
                    crate::longform::TimelineShot { scene_id: "scene1".into(), shot_id: "s2".into(),
                        sequence_index: 2, start_seconds: 5, end_seconds: 10, duration_seconds: 5,
                        predecessor_shot_id: Some("s1".into()) },
                ],
                scenes: vec![crate::longform::TimelineScene { scene_id: "scene1".into(),
                    title: "Arrival".into(), start_seconds: 0, end_seconds: 10,
                    shot_ids: vec!["s1".into(), "s2".into()] }],
            },
            packets: vec![p1, p2],
        };
        let mut store = crate::shot_store::ShotStore::open_in_memory().unwrap();
        let jobs = persist_longform_shot_batch(&mut store, &batch, "pilot-run", false).unwrap();
        assert_eq!(jobs.iter().map(|j| j.shot_id.as_str()).collect::<Vec<_>>(), vec!["s1", "s2"]);
        assert_eq!(store.load("pilot-run:s1").unwrap().1.state, ShotJobState::Draft);
        assert_eq!(store.load("pilot-run:s2").unwrap().1.state, ShotJobState::Draft);
    }

    #[test]
    fn longform_batch_rejects_packet_timeline_mismatch_atomically() {
        let p1 = packet_for_test("wrong-id", 1);
        let batch = LongFormShotBatch {
            timeline: crate::longform::LongFormTimeline {
                schema_version: 1, project_id: "p1".into(), project_title: "Pilot".into(),
                target_duration_seconds: 5, actual_planned_duration_seconds: 5,
                duration_delta_seconds: 0,
                shots: vec![crate::longform::TimelineShot {
                    scene_id: "scene1".into(), shot_id: "s1".into(), sequence_index: 1,
                    start_seconds: 0, end_seconds: 5, duration_seconds: 5,
                    predecessor_shot_id: None,
                }],
                scenes: vec![],
            },
            packets: vec![p1],
        };
        let mut store = crate::shot_store::ShotStore::open_in_memory().unwrap();
        assert!(persist_longform_shot_batch(&mut store, &batch, "pilot", false).is_err());
        assert_eq!(store.list_by_state(ShotJobState::Draft, 10).unwrap().len(), 0);
    }

    #[test]
    fn longform_batch_rejects_empty_job_prefix() {
        let batch = LongFormShotBatch {
            timeline: crate::longform::LongFormTimeline {
                schema_version: 1, project_id: "p1".into(), project_title: "Pilot".into(),
                target_duration_seconds: 1, actual_planned_duration_seconds: 1,
                duration_delta_seconds: 0, shots: vec![], scenes: vec![],
            },
            packets: vec![],
        };
        let mut store = crate::shot_store::ShotStore::open_in_memory().unwrap();
        assert!(persist_longform_shot_batch(&mut store, &batch, " ", false).is_err());
    }
    #[test] fn hosted_job_cannot_be_approved_without_external_and_cost_consent() {
        let mut j=ShotJob::new("j1","s1",true); j.submit_for_approval().unwrap();
        let partial=JobApprovals{generation:true,license:true,hosted_processing:false,cost:false};
        assert_eq!(j.approve(partial),Err(JobError::HostedApprovalRequired));
        let full=JobApprovals{generation:true,license:true,hosted_processing:true,cost:true};
        j.approve(full).unwrap(); assert_eq!(j.state,ShotJobState::Approved);
    }
    #[test] fn local_job_still_requires_generation_and_license_approval() {
        let mut j=ShotJob::new("j1","s1",false); j.submit_for_approval().unwrap();
        assert_eq!(j.approve(JobApprovals{generation:true,license:false,hosted_processing:false,cost:false}),Err(JobError::LicenseApprovalRequired));
    }
    #[test] fn job_cannot_run_without_eligible_installed_engine() {
        let mut j=ShotJob::new("j1","s1",false); j.submit_for_approval().unwrap();
        j.approve(JobApprovals{generation:true,license:true,hosted_processing:false,cost:false}).unwrap();
        assert_eq!(j.queue("candidate",false),Err(JobError::EngineUnavailable));
        j.queue("local-engine",true).unwrap(); j.start().unwrap();
        assert_eq!(j.state,ShotJobState::Running);
    }
    #[test] fn completion_requires_output_receipt() {
        let mut j=ShotJob::new("j1","s1",false); j.submit_for_approval().unwrap();
        j.approve(JobApprovals{generation:true,license:true,hosted_processing:false,cost:false}).unwrap();
        j.queue("local",true).unwrap(); j.start().unwrap();
        assert_eq!(j.succeed("output.mp4".into(),"bad".into()),Err(JobError::OutputReceiptRequired));
        j.succeed("output.mp4".into(),"a".repeat(64)).unwrap();
        assert_eq!(j.state,ShotJobState::Succeeded);
    }
    #[test] fn cannot_skip_approval_or_start_before_queue() {
        let mut j=ShotJob::new("j1","s1",false);
        assert!(j.start().is_err()); assert!(j.queue("local",true).is_err());
    }
}
