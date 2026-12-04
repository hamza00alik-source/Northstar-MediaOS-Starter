//! Verified CPU-only assembly of completed long-form shot clips.
//! This module assembles existing generated clips; it does not perform neural inference or publish.
use crate::{longform::LongFormAssemblyPlan, media_probe::{probe_video, VideoProbe}};
use sha2::{Digest, Sha256};
use std::{
    fs::{self, File, OpenOptions},
    io::{Read, Write},
    path::{Component, Path, PathBuf},
    process::Command,
    time::Duration,
};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum AssemblyError {
    #[error("invalid assembly input: {0}")]
    Invalid(String),
    #[error("filesystem error: {0}")]
    Io(#[from] std::io::Error),
    #[error("clip integrity check failed for shot {0}")]
    ClipIntegrity(String),
    #[error("FFmpeg could not start: {0}")]
    FfmpegLaunch(String),
    #[error("FFmpeg failed: {0}")]
    FfmpegFailed(String),
    #[error("final video verification failed: {0}")]
    Verification(String),
    #[error("continuity feedback persistence failed: {0}")]
    Learning(String),
}

#[derive(Debug, Clone, PartialEq)]
pub struct AssembledVideo {
    pub path: PathBuf,
    pub bytes: u64,
    pub sha256: String,
    pub probe: VideoProbe,
}

fn safe_relative_path(path: &Path) -> bool {
    if path.as_os_str().is_empty() || path.is_absolute() { return false; }
    path.components().all(|part| match part {
        Component::Normal(value) => value.to_str().is_some_and(|s| {
            !s.is_empty() && s.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '-' | '.'))
        }),
        _ => false,
    })
}

fn digest_file(path: &Path) -> Result<(String, u64), AssemblyError> {
    let mut file = File::open(path)?;
    let mut hasher = Sha256::new();
    let mut bytes = 0u64;
    let mut buffer = [0u8; 64 * 1024];
    loop {
        let count = file.read(&mut buffer)?;
        if count == 0 { break; }
        hasher.update(&buffer[..count]);
        bytes = bytes.checked_add(count as u64)
            .ok_or_else(|| AssemblyError::Invalid("file size overflow".into()))?;
    }
    Ok((format!("{:x}", hasher.finalize()), bytes))
}

fn absolute_executable(path: &Path, label: &str) -> Result<PathBuf, AssemblyError> {
    if !path.is_absolute() {
        return Err(AssemblyError::Invalid(format!("{label} path must be absolute")));
    }
    let canonical = path.canonicalize()?;
    if !canonical.is_file() {
        return Err(AssemblyError::Invalid(format!("{label} must be a regular file")));
    }
    Ok(canonical)
}


/// Review result for the final assembled file. Continuity observations must come from
/// a named evaluator; this function does not pretend to run a vision model itself.
#[derive(Debug, Clone, PartialEq)]
pub struct FinalVideoReview {
    pub project_id: String,
    pub output_sha256: String,
    pub output_bytes: u64,
    pub probe: VideoProbe,
    pub continuity: crate::longform::ContinuityReport,
    pub observations: Vec<crate::story::ContinuityObservation>,
    pub quality_gate_passed: bool,
}

/// Binds the continuity assessment to the exact assembled artifact and fails closed
/// if the output file changed after assembly. This does not grant publication/training rights.
pub fn review_assembled_video(
    project: &crate::story::StoryProject,
    video: &AssembledVideo,
    observations: &[crate::story::ContinuityObservation],
    threshold: u8,
) -> Result<FinalVideoReview, AssemblyError> {
    project.validate().map_err(|e| AssemblyError::Invalid(e.to_string()))?;
    let (sha256, bytes) = digest_file(&video.path)?;
    if sha256 != video.sha256 || bytes != video.bytes {
        return Err(AssemblyError::Verification("assembled output changed after verification".into()));
    }
    let planned_duration = project.planned_duration_seconds() as f64;
    if video.probe.width == 0 || video.probe.height == 0
        || (video.probe.duration_seconds - planned_duration).abs() > 1.0
    {
        return Err(AssemblyError::Verification("final video no longer matches the story duration or has invalid dimensions".into()));
    }
    let continuity = crate::longform::ContinuityReport::evaluate(project, observations, threshold)
        .map_err(|e| AssemblyError::Verification(e.to_string()))?;
    let quality_gate_passed = continuity.passed;
    Ok(FinalVideoReview {
        project_id: project.project_id.clone(), output_sha256: sha256, output_bytes: bytes,
        probe: video.probe.clone(), continuity, observations: observations.to_vec(), quality_gate_passed,
    })
}

/// Persist per-shot continuity feedback for later analysis. Training remains blocked
/// unless both the generation receipt grants training rights and a reviewer separately
/// approves the dataset record.
pub fn persist_continuity_feedback(
    store: &mut crate::learning::LearningStore,
    plan: &LongFormAssemblyPlan,
    review: &FinalVideoReview,
) -> Result<usize, AssemblyError> {
    if review.project_id != plan.project_id {
        return Err(AssemblyError::Invalid("review project does not match assembly plan".into()));
    }
    let mut records = Vec::with_capacity(review.observations.len());
    for observation in &review.observations {
        let clip = plan.clips.iter().find(|clip| clip.shot_id == observation.shot_id)
            .ok_or_else(|| AssemblyError::Invalid(format!("review references unknown shot {}", observation.shot_id)))?;
        let identity = format!(
            "{}:{}:{}:{}:{}",
            review.project_id, observation.shot_id, observation.character_id,
            clip.receipt.output_sha256, observation.evaluator_id,
        );
        let mut id_hash = Sha256::new();
        id_hash.update(identity.as_bytes());
        let id = format!("{:x}", id_hash.finalize());
        records.push(crate::learning::ContinuityFeedback {
            id, project_id: review.project_id.clone(), shot_id: observation.shot_id.clone(),
            character_id: observation.character_id.clone(), model_id: clip.receipt.model_id.clone(),
            model_revision: clip.receipt.model_revision.clone(), clip_sha256: clip.receipt.output_sha256.clone(),
            identity_score: observation.identity_score, costume_score: observation.costume_score,
            location_score: observation.location_score, motion_score: observation.motion_score,
            evaluator_id: observation.evaluator_id.clone(), notes: observation.notes.clone(),
            training_rights_granted: clip.receipt.training_allowed, dataset_approved: false,
            created_at: chrono::Utc::now(),
        });
    }
    store.record_continuity_feedback_batch(&records)
        .map_err(|e| AssemblyError::Learning(e.to_string()))
}

/// Copies verified clips into a private per-run staging directory, assembles with
/// software FFmpeg, probes the output, and atomically installs it without overwriting.
/// The output path is relative to media_root; its parent directory must already exist.
pub fn assemble_longform_cpu(
    plan: &LongFormAssemblyPlan,
    media_root: &Path,
    output_relative: &Path,
    ffmpeg_executable: &Path,
    ffprobe_executable: &Path,
) -> Result<AssembledVideo, AssemblyError> {
    if plan.clips.is_empty() || plan.total_duration_seconds == 0
        || plan.width == 0 || plan.height == 0 || plan.fps == 0
    {
        return Err(AssemblyError::Invalid("empty or invalid assembly plan".into()));
    }
    if !safe_relative_path(output_relative) || output_relative.extension().and_then(|s| s.to_str()) != Some("mp4") {
        return Err(AssemblyError::Invalid("output must be a safe relative .mp4 path".into()));
    }
    let root = media_root.canonicalize()?;
    if !root.is_dir() { return Err(AssemblyError::Invalid("media root must be a directory".into())); }
    let ffmpeg = absolute_executable(ffmpeg_executable, "FFmpeg")?;
    let ffprobe = absolute_executable(ffprobe_executable, "ffprobe")?;

    let output_parent = root.join(output_relative.parent().unwrap_or_else(|| Path::new("")));
    let output_parent = output_parent.canonicalize()?;
    if !output_parent.starts_with(&root) || !output_parent.is_dir() {
        return Err(AssemblyError::Invalid("output directory must exist inside media root".into()));
    }
    let output_name = output_relative.file_name()
        .ok_or_else(|| AssemblyError::Invalid("output filename is required".into()))?;
    let final_path = output_parent.join(output_name);
    if final_path.exists() {
        return Err(AssemblyError::Invalid("output already exists".into()));
    }

    let staging = root.join(format!(".northstar-assembly-{}", Uuid::new_v4()));
    fs::create_dir(&staging)?;
    let execution = (|| -> Result<AssembledVideo, AssemblyError> {
        let manifest_path = staging.join("concat.txt");
        let temp_output = staging.join("assembled.mp4");
        let mut manifest = OpenOptions::new().write(true).create_new(true).open(&manifest_path)?;

        for (index, clip) in plan.clips.iter().enumerate() {
            let relative = Path::new(&clip.relative_path);
            if !safe_relative_path(relative) {
                return Err(AssemblyError::Invalid(format!("unsafe path for shot {}", clip.shot_id)));
            }
            let source = root.join(relative).canonicalize()?;
            if !source.starts_with(&root) || !source.is_file() {
                return Err(AssemblyError::Invalid(format!("clip escapes media root: {}", clip.shot_id)));
            }
            let (source_digest, source_bytes) = digest_file(&source)?;
            if source_digest != clip.receipt.output_sha256.to_ascii_lowercase()
                || source_bytes != clip.receipt.output_bytes
                || source_digest != clip.observed_sha256.to_ascii_lowercase()
                || source_bytes != clip.observed_bytes
            {
                return Err(AssemblyError::ClipIntegrity(clip.shot_id.clone()));
            }

            // Snapshot bytes into the private staging directory to avoid path/symlink races.
            let staged_name = format!("clip_{index:06}.mp4");
            let staged_path = staging.join(&staged_name);
            let mut staged = OpenOptions::new().write(true).create_new(true).open(&staged_path)?;
            let mut input = File::open(&source)?;
            std::io::copy(&mut input, &mut staged)?;
            staged.sync_all()?;
            drop(staged);
            let (staged_digest, staged_bytes) = digest_file(&staged_path)?;
            if staged_digest != source_digest || staged_bytes != source_bytes {
                return Err(AssemblyError::ClipIntegrity(clip.shot_id.clone()));
            }
            writeln!(manifest, "file '{staged_name}'")?;
        }
        manifest.sync_all()?;
        drop(manifest);

        let status = Command::new(&ffmpeg)
            .current_dir(&staging)
            .args(["-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-f", "concat", "-safe", "1", "-i", "concat.txt",
                "-map", "0:v:0", "-an", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "20", "-pix_fmt", "yuv420p", "-r"])
            .arg(plan.fps.to_string())
            .args(["-movflags", "+faststart", "assembled.mp4"])
            .status()
            .map_err(|e| AssemblyError::FfmpegLaunch(e.to_string()))?;
        if !status.success() {
            return Err(AssemblyError::FfmpegFailed(format!("process exited with {status}")));
        }
        let metadata = fs::metadata(&temp_output)?;
        if !metadata.is_file() || metadata.len() == 0 {
            return Err(AssemblyError::Verification("FFmpeg produced no output".into()));
        }
        let probe = probe_video(&ffprobe, &temp_output, Duration::from_secs(120))
            .map_err(|e| AssemblyError::Verification(e.to_string()))?;
        let actual_fps = probe.fps_num as f64 / probe.fps_den as f64;
        if probe.width != u32::from(plan.width) || probe.height != u32::from(plan.height)
            || (actual_fps - f64::from(plan.fps)).abs() > 0.1
            || (probe.duration_seconds - f64::from(plan.total_duration_seconds)).abs() > 1.0
        {
            return Err(AssemblyError::Verification("final dimensions, frame rate, or duration do not match the assembly plan".into()));
        }
        let (sha256, bytes) = digest_file(&temp_output)?;
        // Hard-link installation is atomic and fails if another process created the destination.
        fs::hard_link(&temp_output, &final_path)?;
        Ok(AssembledVideo { path: final_path, bytes, sha256, probe })
    })();
    let cleanup = fs::remove_dir_all(&staging);
    match (execution, cleanup) {
        (Ok(result), Ok(())) => Ok(result),
        (Err(error), _) => Err(error),
        (Ok(_), Err(error)) => Err(AssemblyError::Io(error)),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{generation::{GenerationReceipt, RuntimeKind}, longform::CompletedShotClip};

    fn find_binary(name: &str) -> Option<PathBuf> {
        std::env::split_paths(&std::env::var_os("PATH")?).map(|p| p.join(name))
            .find(|p| p.is_file()).and_then(|p| p.canonicalize().ok())
    }

    #[test]
    fn rejects_traversal_and_shell_sensitive_manifest_paths() {
        for value in ["../escape.mp4", "/absolute.mp4", "clips/a'b.mp4", "clips/a\\b.mp4", "clips/a b.mp4"] {
            assert!(!safe_relative_path(Path::new(value)), "accepted {value}");
        }
        assert!(safe_relative_path(Path::new("clips/shot_01-v2.mp4")));
        for value in ["C:/outside.mp4", "clips/line\\nbreak.mp4", "clips/name:stream.mp4"] {
            assert!(!safe_relative_path(Path::new(value)), "accepted {value:?}");
        }
    }

    #[test]
    fn hashes_files_with_size() {
        let dir = tempfile::tempdir().unwrap();
        let file = dir.path().join("sample.bin");
        fs::write(&file, b"northstar").unwrap();
        let (hash, size) = digest_file(&file).unwrap();
        assert_eq!(size, 9);
        assert_eq!(hash, "634c994592e182e3666815b60e7cec0eece3c758f4026146d0ed6762c4a6abc0");
    }

    fn review_project() -> crate::story::StoryProject {
        use crate::story::{CharacterBible, CharacterReference, Costume, LocationBible, ReferenceView, ScenePlan, ShotPlan};
        use std::collections::BTreeMap;
        let character = CharacterBible {
            character_id: "c1".into(), canonical_name: "Mira".into(), immutable_identity: "stable identity".into(),
            age_description: "adult".into(), physical_traits: BTreeMap::new(), personality_traits: vec![],
            voice_profile: None, default_costume_id: "outfit1".into(),
            references: vec![CharacterReference { asset_id: "ref1".into(), asset_sha256: "a".repeat(64), view: ReferenceView::Front, approved: true }],
            version: 1,
        };
        let shot = |id: &str, order: u32, previous: Option<&str>| ShotPlan {
            shot_id: id.into(), scene_id: "scene1".into(), order, duration_seconds: 1,
            prompt: "Mira walks".into(), character_ids: vec!["c1".into()],
            costume_by_character: BTreeMap::from([("c1".into(), "outfit1".into())]),
            location_id: "loc1".into(), previous_shot_id: previous.map(str::to_string),
            required_reference_asset_ids: vec!["ref1".into()], continuity_notes: vec![],
            target_aspect_ratio: "1:1".into(),
        };
        crate::story::StoryProject {
            schema_version: 1, project_id: "integration-test".into(), title: "Review test".into(),
            language: "en".into(), target_duration_seconds: 2, characters: vec![character],
            costumes: vec![Costume { costume_id: "outfit1".into(), label: "Default".into(), description: "Blue coat".into(), reference_asset_ids: vec![] }],
            locations: vec![LocationBible { location_id: "loc1".into(), name: "Studio".into(), visual_description: "Plain studio".into(), continuity_notes: vec![], reference_asset_ids: vec![] }],
            scenes: vec![ScenePlan { scene_id: "scene1".into(), title: "Test".into(), order: 1, time_and_place: "Now".into(), story_purpose: "Test".into(), shot_ids: vec!["shot-0".into(), "shot-1".into()] }],
            shots: vec![shot("shot-0", 1, None), shot("shot-1", 2, Some("shot-0"))],
            continuity_rules: vec!["Keep character stable".into()],
        }
    }

    #[test]
    fn assembles_verified_real_mp4_clips_on_cpu_when_ffmpeg_is_available() {
        let Some(ffmpeg) = find_binary(if cfg!(windows) { "ffmpeg.exe" } else { "ffmpeg" }) else { return; };
        let Some(ffprobe) = find_binary(if cfg!(windows) { "ffprobe.exe" } else { "ffprobe" }) else { return; };
        let dir = tempfile::tempdir().unwrap();
        let mut clips = Vec::new();
        for (index, color) in ["red", "blue"].iter().enumerate() {
            let name = format!("shot_{index:02}.mp4");
            let path = dir.path().join(&name);
            let status = Command::new(&ffmpeg)
                .args(["-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i"])
                .arg(format!("color=c={color}:s=320x320:r=12"))
                .args(["-t", "1", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p"])
                .arg(&path).status().unwrap();
            assert!(status.success());
            let (sha256, bytes) = digest_file(&path).unwrap();
            let probe = probe_video(&ffprobe, &path, Duration::from_secs(30)).unwrap();
            let receipt = GenerationReceipt {
                schema_version: 1, request_id: format!("job-{index}"), model_id: "test-model".into(),
                model_revision: "test-revision".into(), output_sha256: sha256.clone(),
                output_bytes: bytes, duration_seconds: 1.0, width: 320, height: 320, fps: 12,
                runtime: RuntimeKind::Local, publication_allowed: false, training_allowed: false,
            };
            clips.push(CompletedShotClip {
                shot_id: format!("shot-{index}"), job_id: format!("job-{index}"),
                relative_path: name, receipt, observed_sha256: sha256, observed_bytes: bytes, probe,
            });
        }
        let plan = LongFormAssemblyPlan {
            project_id: "integration-test".into(), width: 320, height: 320, fps: 12,
            total_duration_seconds: 2, clips, concat_manifest: String::new(),
        };
        let result = assemble_longform_cpu(&plan, dir.path(), Path::new("final.mp4"), &ffmpeg, &ffprobe).unwrap();
        assert!(result.path.is_file());
        assert!(result.bytes > 1000);
        assert_eq!((result.probe.width, result.probe.height), (320, 320));
        assert!((result.probe.duration_seconds - 2.0).abs() < 0.5);
        let project = review_project();
        let observations = ["shot-0", "shot-1"].iter().map(|shot_id| crate::story::ContinuityObservation {
            shot_id: (*shot_id).into(), character_id: "c1".into(), identity_score: 95,
            costume_score: 95, location_score: 95, motion_score: 95,
            evaluator_id: "manual-review-v1".into(), notes: vec![],
        }).collect::<Vec<_>>();
        let review = review_assembled_video(&project, &result, &observations, 80).unwrap();
        assert!(review.quality_gate_passed);
        assert_eq!(review.continuity.expected_observations, 2);
        let mut learning = crate::learning::LearningStore::open_in_memory().unwrap();
        assert_eq!(persist_continuity_feedback(&mut learning, &plan, &review).unwrap(), 2);
        assert_eq!(persist_continuity_feedback(&mut learning, &plan, &review).unwrap(), 0);
        assert!(learning.approved_continuity_feedback("test-model", 10).unwrap().is_empty());
        let mut failed_observations = observations.clone();
        failed_observations[1].identity_score = 40;
        let failed_review = review_assembled_video(&project, &result, &failed_observations, 80).unwrap();
        assert!(!failed_review.quality_gate_passed);
        assert!(assemble_longform_cpu(&plan, dir.path(), Path::new("final.mp4"), &ffmpeg, &ffprobe).is_err());
        assert!(!fs::read_dir(dir.path()).unwrap().any(|entry| entry.unwrap().file_name().to_string_lossy().starts_with(".northstar-assembly-")));
    }
}
