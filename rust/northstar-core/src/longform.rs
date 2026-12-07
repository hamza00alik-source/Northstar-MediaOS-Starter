//! Long-form timeline compilation and continuity acceptance gates.
//! This module plans a complete ordered story timeline; it does not generate media.
use crate::story::{ContinuityObservation, StoryProject};
use serde::{Deserialize, Serialize};
use std::collections::BTreeSet;
use thiserror::Error;

pub const LONGFORM_SCHEMA_VERSION: u16 = 1;

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TimelineShot {
    pub scene_id: String,
    pub shot_id: String,
    pub sequence_index: u32,
    pub start_seconds: u32,
    pub end_seconds: u32,
    pub duration_seconds: u16,
    pub predecessor_shot_id: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TimelineScene {
    pub scene_id: String,
    pub title: String,
    pub start_seconds: u32,
    pub end_seconds: u32,
    pub shot_ids: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct LongFormTimeline {
    pub schema_version: u16,
    pub project_id: String,
    pub project_title: String,
    pub target_duration_seconds: u32,
    pub actual_planned_duration_seconds: u32,
    pub duration_delta_seconds: i64,
    pub shots: Vec<TimelineShot>,
    pub scenes: Vec<TimelineScene>,
}

impl LongFormTimeline {
    /// Compile stable scene/shot order into a contiguous, gap-free timeline.
    /// The source project is validated before any timeline is produced.
    pub fn compile(project: &StoryProject) -> Result<Self, LongFormError> {
        project.validate().map_err(|e| LongFormError::InvalidStory(e.to_string()))?;

        let mut scenes: Vec<_> = project.scenes.iter().collect();
        scenes.sort_by(|a, b| a.order.cmp(&b.order).then_with(|| a.scene_id.cmp(&b.scene_id)));
        let mut scene_orders = BTreeSet::new();
        for scene in &scenes {
            if !scene_orders.insert(scene.order) {
                return Err(LongFormError::DuplicateSceneOrder(scene.order));
            }
        }

        let mut timeline_shots = Vec::new();
        let mut timeline_scenes = Vec::new();
        let mut cursor = 0u32;
        let mut sequence_index = 0u32;
        let mut previous_shot_id: Option<String> = None;

        for scene in scenes {
            let scene_start = cursor;
            let mut shots: Vec<_> = project.shots.iter()
                .filter(|shot| shot.scene_id == scene.scene_id)
                .collect();
            shots.sort_by(|a, b| a.order.cmp(&b.order).then_with(|| a.shot_id.cmp(&b.shot_id)));

            let mut shot_orders = BTreeSet::new();
            let mut scene_shot_ids = Vec::with_capacity(shots.len());
            for shot in shots {
                if !shot_orders.insert(shot.order) {
                    return Err(LongFormError::DuplicateShotOrder {
                        scene_id: scene.scene_id.clone(),
                        order: shot.order,
                    });
                }
                if shot.previous_shot_id.as_deref() != previous_shot_id.as_deref() {
                    return Err(LongFormError::BrokenPredecessor {
                        shot_id: shot.shot_id.clone(),
                        expected: previous_shot_id.clone(),
                        declared: shot.previous_shot_id.clone(),
                    });
                }
                let start = cursor;
                cursor = cursor.checked_add(u32::from(shot.duration_seconds))
                    .ok_or(LongFormError::DurationOverflow)?;
                sequence_index += 1;
                scene_shot_ids.push(shot.shot_id.clone());
                timeline_shots.push(TimelineShot {
                    scene_id: scene.scene_id.clone(),
                    shot_id: shot.shot_id.clone(),
                    sequence_index,
                    start_seconds: start,
                    end_seconds: cursor,
                    duration_seconds: shot.duration_seconds,
                    predecessor_shot_id: previous_shot_id.clone(),
                });
                previous_shot_id = Some(shot.shot_id.clone());
            }
            timeline_scenes.push(TimelineScene {
                scene_id: scene.scene_id.clone(),
                title: scene.title.clone(),
                start_seconds: scene_start,
                end_seconds: cursor,
                shot_ids: scene_shot_ids,
            });
        }

        let actual = cursor;
        Ok(Self {
            schema_version: LONGFORM_SCHEMA_VERSION,
            project_id: project.project_id.clone(),
            project_title: project.title.clone(),
            target_duration_seconds: project.target_duration_seconds,
            actual_planned_duration_seconds: actual,
            duration_delta_seconds: i64::from(actual) - i64::from(project.target_duration_seconds),
            shots: timeline_shots,
            scenes: timeline_scenes,
        })
    }
}

/// A completed, locally stored clip paired with its immutable generation receipt
/// and independent ffprobe inspection.
#[derive(Debug, Clone, PartialEq)]
pub struct CompletedShotClip {
    pub shot_id: String,
    pub job_id: String,
    pub relative_path: String,
    pub receipt: crate::generation::GenerationReceipt,
    /// SHA-256 and byte length measured from the actual local file before assembly.
    pub observed_sha256: String,
    pub observed_bytes: u64,
    pub probe: crate::media_probe::VideoProbe,
}

/// Ordered, validated inputs for final long-form assembly.
/// This is a manifest only; it does not invoke FFmpeg or publish the result.
#[derive(Debug, Clone, PartialEq)]
pub struct LongFormAssemblyPlan {
    pub project_id: String,
    pub width: u16,
    pub height: u16,
    pub fps: u16,
    pub total_duration_seconds: u32,
    pub clips: Vec<CompletedShotClip>,
    pub concat_manifest: String,
}

impl LongFormAssemblyPlan {
    pub fn compile(
        timeline: &LongFormTimeline,
        completed: &[CompletedShotClip],
        width: u16,
        height: u16,
        fps: u16,
    ) -> Result<Self, LongFormError> {
        if timeline.schema_version != LONGFORM_SCHEMA_VERSION
            || timeline.project_id.trim().is_empty()
            || timeline.shots.is_empty()
            || !(64..=4096).contains(&width)
            || !(64..=4096).contains(&height)
            || !(1..=60).contains(&fps)
        {
            return Err(LongFormError::InvalidAssemblyConfiguration);
        }
        if completed.len() != timeline.shots.len() {
            return Err(LongFormError::IncompleteAssembly {
                expected: timeline.shots.len(),
                received: completed.len(),
            });
        }
        let mut expected_start = 0u32;
        let mut previous: Option<&str> = None;
        for (index, shot) in timeline.shots.iter().enumerate() {
            if shot.sequence_index != index as u32 + 1
                || shot.start_seconds != expected_start
                || shot.end_seconds != shot.start_seconds + u32::from(shot.duration_seconds)
                || shot.predecessor_shot_id.as_deref() != previous
            {
                return Err(LongFormError::InvalidTimelineForAssembly);
            }
            expected_start = shot.end_seconds;
            previous = Some(shot.shot_id.as_str());
        }
        if expected_start != timeline.actual_planned_duration_seconds {
            return Err(LongFormError::InvalidTimelineForAssembly);
        }

        let mut by_shot = std::collections::BTreeMap::new();
        for clip in completed {
            if clip.shot_id.trim().is_empty() || clip.job_id.trim().is_empty()
                || by_shot.insert(clip.shot_id.as_str(), clip).is_some()
            {
                return Err(LongFormError::DuplicateOrInvalidClip(clip.shot_id.clone()));
            }
        }

        let mut ordered = Vec::with_capacity(timeline.shots.len());
        let mut manifest = String::new();
        for shot in &timeline.shots {
            let clip = by_shot.get(shot.shot_id.as_str())
                .ok_or_else(|| LongFormError::MissingClip(shot.shot_id.clone()))?;
            if clip.receipt.request_id != clip.job_id {
                return Err(LongFormError::ReceiptJobMismatch(shot.shot_id.clone()));
            }
            clip.receipt.validate().map_err(|e| LongFormError::InvalidClipReceipt {
                shot_id: shot.shot_id.clone(),
                reason: e.to_string(),
            })?;
            if clip.observed_sha256.to_ascii_lowercase() != clip.receipt.output_sha256.to_ascii_lowercase()
                || clip.observed_bytes != clip.receipt.output_bytes
            {
                return Err(LongFormError::ClipDigestMismatch(shot.shot_id.clone()));
            }
            crate::media_probe::validate_probe_against_receipt(&clip.probe, &clip.receipt)
                .map_err(|e| LongFormError::InvalidClipProbe {
                    shot_id: shot.shot_id.clone(),
                    reason: e.to_string(),
                })?;
            if clip.receipt.width != width || clip.receipt.height != height
                || (f64::from(clip.receipt.fps) - f64::from(fps)).abs() > 0.1
                || (f64::from(clip.receipt.duration_seconds) - f64::from(shot.duration_seconds)).abs() > 0.5
            {
                return Err(LongFormError::ClipFormatMismatch(shot.shot_id.clone()));
            }
            if !safe_relative_media_path(&clip.relative_path) {
                return Err(LongFormError::UnsafeClipPath(shot.shot_id.clone()));
            }
            manifest.push_str("file '");
            manifest.push_str(&clip.relative_path);
            manifest.push_str("'\n");
            ordered.push((*clip).clone());
        }
        Ok(Self {
            project_id: timeline.project_id.clone(),
            width,
            height,
            fps,
            total_duration_seconds: timeline.actual_planned_duration_seconds,
            clips: ordered,
            concat_manifest: manifest,
        })
    }
}

fn safe_relative_media_path(value: &str) -> bool {
    if value.is_empty() || value.len() > 512 || value.starts_with('/') || value.contains('\\')
        || value.chars().any(|ch| ch.is_control() || ch == '\'' || ch == '\\')
    {
        return false;
    }
    value.split('/').all(|part| !part.is_empty() && part != "." && part != "..")
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ContinuityFailure {
    pub shot_id: String,
    pub character_id: String,
    pub failed_dimensions: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ContinuityReport {
    pub threshold: u8,
    pub expected_observations: usize,
    pub received_observations: usize,
    pub failures: Vec<ContinuityFailure>,
    pub passed: bool,
}

impl ContinuityReport {
    /// Require one observation for every character in every shot.
    /// A missing observation fails closed; scores never grant publication rights.
    pub fn evaluate(
        project: &StoryProject,
        observations: &[ContinuityObservation],
        threshold: u8,
    ) -> Result<Self, LongFormError> {
        project.validate().map_err(|e| LongFormError::InvalidStory(e.to_string()))?;
        if threshold > 100 {
            return Err(LongFormError::InvalidThreshold(threshold));
        }

        let mut expected = BTreeSet::new();
        for shot in &project.shots {
            for character_id in &shot.character_ids {
                expected.insert((shot.shot_id.clone(), character_id.clone()));
            }
        }

        let mut seen = BTreeSet::new();
        let mut failures = Vec::new();
        for observation in observations {
            if observation.identity_score > 100 || observation.costume_score > 100
                || observation.location_score > 100 || observation.motion_score > 100 {
                return Err(LongFormError::InvalidScore {
                    shot_id: observation.shot_id.clone(),
                    character_id: observation.character_id.clone(),
                });
            }
            let key = (observation.shot_id.clone(), observation.character_id.clone());
            if !expected.contains(&key) {
                return Err(LongFormError::UnexpectedObservation {
                    shot_id: key.0,
                    character_id: key.1,
                });
            }
            if !seen.insert(key.clone()) {
                return Err(LongFormError::DuplicateObservation {
                    shot_id: key.0,
                    character_id: key.1,
                });
            }
            if observation.evaluator_id.trim().is_empty() {
                return Err(LongFormError::MissingEvaluator {
                    shot_id: key.0,
                    character_id: key.1,
                });
            }
            let mut failed = Vec::new();
            for (name, score) in [
                ("identity", observation.identity_score),
                ("costume", observation.costume_score),
                ("location", observation.location_score),
                ("motion", observation.motion_score),
            ] {
                if score < threshold { failed.push(name.to_string()); }
            }
            if !failed.is_empty() {
                failures.push(ContinuityFailure {
                    shot_id: observation.shot_id.clone(),
                    character_id: observation.character_id.clone(),
                    failed_dimensions: failed,
                });
            }
        }

        for (shot_id, character_id) in &expected {
            if !seen.contains(&(shot_id.clone(), character_id.clone())) {
                failures.push(ContinuityFailure {
                    shot_id: shot_id.clone(),
                    character_id: character_id.clone(),
                    failed_dimensions: vec!["missing_observation".into()],
                });
            }
        }
        failures.sort_by(|a, b| (&a.shot_id, &a.character_id).cmp(&(&b.shot_id, &b.character_id)));
        let passed = failures.is_empty() && seen.len() == expected.len();
        Ok(Self {
            threshold,
            expected_observations: expected.len(),
            received_observations: seen.len(),
            failures,
            passed,
        })
    }
}

#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum LongFormError {
    #[error("story project is invalid: {0}")]
    InvalidStory(String),
    #[error("duplicate scene order {0}")]
    DuplicateSceneOrder(u32),
    #[error("scene {scene_id} has duplicate shot order {order}")]
    DuplicateShotOrder { scene_id: String, order: u32 },
    #[error("shot {shot_id} declares predecessor {declared:?}, expected {expected:?}")]
    BrokenPredecessor { shot_id: String, expected: Option<String>, declared: Option<String> },
    #[error("timeline duration overflow")]
    DurationOverflow,
    #[error("continuity threshold {0} is outside 0..=100")]
    InvalidThreshold(u8),
    #[error("shot {shot_id} character {character_id} has a score outside 0..=100")]
    InvalidScore { shot_id: String, character_id: String },
    #[error("unexpected continuity observation for shot {shot_id}, character {character_id}")]
    UnexpectedObservation { shot_id: String, character_id: String },
    #[error("duplicate continuity observation for shot {shot_id}, character {character_id}")]
    DuplicateObservation { shot_id: String, character_id: String },
    #[error("missing evaluator for shot {shot_id}, character {character_id}")]
    MissingEvaluator { shot_id: String, character_id: String },
    #[error("invalid long-form assembly configuration")]
    InvalidAssemblyConfiguration,
    #[error("assembly has {received} completed clips; expected {expected}")]
    IncompleteAssembly { expected: usize, received: usize },
    #[error("duplicate or invalid completed clip for shot {0}")]
    DuplicateOrInvalidClip(String),
    #[error("completed clip missing for shot {0}")]
    MissingClip(String),
    #[error("clip receipt request does not match job for shot {0}")]
    ReceiptJobMismatch(String),
    #[error("invalid generation receipt for shot {shot_id}: {reason}")]
    InvalidClipReceipt { shot_id: String, reason: String },
    #[error("invalid media probe for shot {shot_id}: {reason}")]
    InvalidClipProbe { shot_id: String, reason: String },
    #[error("clip format or duration differs from assembly target for shot {0}")]
    ClipFormatMismatch(String),
    #[error("unsafe relative clip path for shot {0}")]
    UnsafeClipPath(String),
    #[error("timeline ordering or duration metadata is invalid for assembly")]
    InvalidTimelineForAssembly,
    #[error("actual clip file digest or size differs from its generation receipt for shot {0}")]
    ClipDigestMismatch(String),
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::story::{CharacterBible, CharacterReference, Costume, LocationBible, ReferenceView, ScenePlan, ShotPlan};
    use std::collections::BTreeMap;

    fn project() -> StoryProject {
        let character = CharacterBible {
            character_id: "c1".into(), canonical_name: "Mira".into(),
            immutable_identity: "stable identity".into(), age_description: "adult".into(),
            physical_traits: BTreeMap::new(), personality_traits: vec![],
            voice_profile: None, default_costume_id: "costume1".into(),
            references: vec![CharacterReference {
                asset_id: "ref1".into(), asset_sha256: "a".repeat(64),
                view: ReferenceView::Front, approved: true,
            }], version: 1,
        };
        let shot = |id: &str, scene: &str, order: u32, duration: u16, previous: Option<&str>| ShotPlan {
            shot_id: id.into(), scene_id: scene.into(), order, duration_seconds: duration,
            prompt: "Mira walks forward".into(), character_ids: vec!["c1".into()],
            costume_by_character: BTreeMap::from([("c1".into(), "costume1".into())]),
            location_id: "loc1".into(), previous_shot_id: previous.map(str::to_string),
            required_reference_asset_ids: vec!["ref1".into()], continuity_notes: vec![],
            target_aspect_ratio: "16:9".into(),
        };
        StoryProject {
            schema_version: 1, project_id: "project1".into(), title: "Pilot".into(),
            language: "en".into(), target_duration_seconds: 20,
            characters: vec![character],
            costumes: vec![Costume { costume_id: "costume1".into(), label: "Default".into(), description: "Blue coat".into(), reference_asset_ids: vec![] }],
            locations: vec![LocationBible { location_id: "loc1".into(), name: "Cafe".into(), visual_description: "Warm cafe".into(), continuity_notes: vec![], reference_asset_ids: vec![] }],
            scenes: vec![
                ScenePlan { scene_id: "scene2".into(), title: "Exit".into(), order: 2, time_and_place: "Later".into(), story_purpose: "Transition".into(), shot_ids: vec!["s3".into()] },
                ScenePlan { scene_id: "scene1".into(), title: "Arrival".into(), order: 1, time_and_place: "Evening".into(), story_purpose: "Setup".into(), shot_ids: vec!["s1".into(), "s2".into()] },
            ],
            shots: vec![shot("s3", "scene2", 1, 5, Some("s2")), shot("s2", "scene1", 2, 7, Some("s1")), shot("s1", "scene1", 1, 8, None)],
            continuity_rules: vec!["Keep identity stable".into()],
        }
    }

    #[test]
    fn compiles_ordered_gap_free_multi_scene_timeline() {
        let timeline = LongFormTimeline::compile(&project()).unwrap();
        assert_eq!(timeline.shots.iter().map(|s| s.shot_id.as_str()).collect::<Vec<_>>(), vec!["s1", "s2", "s3"]);
        assert_eq!(timeline.shots[0].start_seconds, 0);
        assert_eq!(timeline.shots[1].start_seconds, 8);
        assert_eq!(timeline.shots[2].start_seconds, 15);
        assert_eq!(timeline.scenes[1].start_seconds, 15);
        assert_eq!(timeline.actual_planned_duration_seconds, 20);
        assert_eq!(timeline.duration_delta_seconds, 0);
    }

    fn clip_for(shot_id: &str, job_id: &str, duration: f32) -> CompletedShotClip {
        CompletedShotClip {
            shot_id: shot_id.into(),
            job_id: job_id.into(),
            relative_path: format!("clips/{shot_id}.mp4"),
            receipt: crate::generation::GenerationReceipt {
                schema_version: 1, request_id: job_id.into(), model_id: "local-video".into(),
                model_revision: "cpu-v1".into(), output_sha256: "a".repeat(64),
                output_bytes: 1024, duration_seconds: duration, width: 640, height: 360,
                fps: 24, runtime: crate::generation::RuntimeKind::Local,
                publication_allowed: false, training_allowed: false,
            },
            observed_sha256: "a".repeat(64),
            observed_bytes: 1024,
            probe: crate::media_probe::VideoProbe {
                container: "mov,mp4".into(), codec: "h264".into(), width: 640, height: 360,
                fps_num: 24, fps_den: 1, duration_seconds: f64::from(duration),
                audio_streams: 0, subtitle_streams: 0,
            },
        }
    }

    #[test]
    fn assembly_plan_orders_clips_by_story_timeline_not_input_order() {
        let timeline = LongFormTimeline::compile(&project()).unwrap();
        let clips = vec![clip_for("s3", "job3", 5.0), clip_for("s1", "job1", 8.0), clip_for("s2", "job2", 7.0)];
        let plan = LongFormAssemblyPlan::compile(&timeline, &clips, 640, 360, 24).unwrap();
        assert_eq!(plan.clips.iter().map(|c| c.shot_id.as_str()).collect::<Vec<_>>(), vec!["s1", "s2", "s3"]);
        assert_eq!(plan.total_duration_seconds, 20);
        assert_eq!(plan.concat_manifest, "file 'clips/s1.mp4'\nfile 'clips/s2.mp4'\nfile 'clips/s3.mp4'\n");
    }

    #[test]
    fn assembly_plan_rejects_missing_clips_and_receipt_mismatch() {
        let timeline = LongFormTimeline::compile(&project()).unwrap();
        let clips = vec![clip_for("s1", "job1", 8.0)];
        assert!(matches!(
            LongFormAssemblyPlan::compile(&timeline, &clips, 640, 360, 24),
            Err(LongFormError::IncompleteAssembly { .. })
        ));
        let mut all = vec![clip_for("s1", "job1", 8.0), clip_for("s2", "job2", 7.0), clip_for("s3", "job3", 5.0)];
        all[1].receipt.request_id = "wrong-job".into();
        assert!(matches!(
            LongFormAssemblyPlan::compile(&timeline, &all, 640, 360, 24),
            Err(LongFormError::ReceiptJobMismatch(_))
        ));
    }

    #[test]
    fn assembly_plan_rejects_clip_file_digest_drift() {
        let timeline = LongFormTimeline::compile(&project()).unwrap();
        let mut clips = vec![clip_for("s1", "job1", 8.0), clip_for("s2", "job2", 7.0), clip_for("s3", "job3", 5.0)];
        clips[1].observed_sha256 = "b".repeat(64);
        assert!(matches!(
            LongFormAssemblyPlan::compile(&timeline, &clips, 640, 360, 24),
            Err(LongFormError::ClipDigestMismatch(id)) if id == "s2"
        ));
    }

    #[test]
    fn assembly_plan_rejects_unsafe_paths_and_inconsistent_clips() {
        let timeline = LongFormTimeline::compile(&project()).unwrap();
        let mut clips = vec![clip_for("s1", "job1", 8.0), clip_for("s2", "job2", 7.0), clip_for("s3", "job3", 5.0)];
        clips[0].relative_path = "../outside.mp4".into();
        assert!(matches!(
            LongFormAssemblyPlan::compile(&timeline, &clips, 640, 360, 24),
            Err(LongFormError::UnsafeClipPath(_))
        ));
        clips[0] = clip_for("s1", "job1", 6.0);
        assert!(matches!(
            LongFormAssemblyPlan::compile(&timeline, &clips, 640, 360, 24),
            Err(LongFormError::ClipFormatMismatch(_))
        ));
    }

    #[test]
    fn predecessor_must_be_previous_shot_in_story_order() {
        let mut p = project();
        p.shots[0].previous_shot_id = Some("s1".into());
        assert!(matches!(LongFormTimeline::compile(&p), Err(LongFormError::BrokenPredecessor { .. })));
    }

    #[test]
    fn missing_predecessor_is_rejected_after_first_shot() {
        let mut p = project();
        p.shots.iter_mut().find(|s| s.shot_id == "s2").unwrap().previous_shot_id = None;
        assert!(matches!(LongFormTimeline::compile(&p), Err(LongFormError::BrokenPredecessor {
            shot_id, expected: Some(_), declared: None
        }) if shot_id == "s2"));
    }

    #[test]
    fn duration_delta_is_reported_not_hidden() {
        let mut p = project();
        p.target_duration_seconds = 60;
        let timeline = LongFormTimeline::compile(&p).unwrap();
        assert_eq!(timeline.duration_delta_seconds, -40);
    }

    #[test]
    fn continuity_gate_fails_closed_when_observation_is_missing() {
        let p = project();
        let report = ContinuityReport::evaluate(&p, &[], 80).unwrap();
        assert!(!report.passed);
        assert_eq!(report.expected_observations, 3);
        assert_eq!(report.failures[0].failed_dimensions, vec!["missing_observation"]);
    }

    #[test]
    fn continuity_gate_requires_all_dimensions_to_pass() {
        let p = project();
        let observations = p.shots.iter().map(|s| ContinuityObservation {
            shot_id: s.shot_id.clone(), character_id: "c1".into(),
            identity_score: 95, costume_score: 90, location_score: 92,
            motion_score: if s.shot_id == "s2" { 60 } else { 90 },
            evaluator_id: "human-review-v1".into(), notes: vec![],
        }).collect::<Vec<_>>();
        let report = ContinuityReport::evaluate(&p, &observations, 80).unwrap();
        assert!(!report.passed);
        assert_eq!(report.failures.len(), 1);
        assert_eq!(report.failures[0].failed_dimensions, vec!["motion"]);
    }

    #[test]
    fn duplicate_and_unknown_observations_are_rejected() {
        let p = project();
        let obs = ContinuityObservation {
            shot_id: "s1".into(), character_id: "c1".into(),
            identity_score: 90, costume_score: 90, location_score: 90, motion_score: 90,
            evaluator_id: "reviewer".into(), notes: vec![],
        };
        assert!(matches!(ContinuityReport::evaluate(&p, &[obs.clone(), obs], 80), Err(LongFormError::DuplicateObservation { .. })));
        let unknown = ContinuityObservation { shot_id: "ghost".into(), character_id: "c1".into(), identity_score: 90, costume_score: 90, location_score: 90, motion_score: 90, evaluator_id: "reviewer".into(), notes: vec![] };
        assert!(matches!(ContinuityReport::evaluate(&p, &[unknown], 80), Err(LongFormError::UnexpectedObservation { .. })));
    }
}
