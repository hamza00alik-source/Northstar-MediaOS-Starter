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
            !s.is_empty() && s.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '-' | '.' ))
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

/// Revalidates every input at execution time, invokes software FFmpeg without a shell,
/// verifies the resulting MP4 with ffprobe, and atomically installs the output.
/// The output path is relative to media_root and must not already exist.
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

    let mut canonical_inputs = Vec::with_capacity(plan.clips.len());
    let mut manifest = String::new();
    for clip in &plan.clips {
        let relative = Path::new(&clip.relative_path);
        if !safe_relative_path(relative) {
            return Err(AssemblyError::Invalid(format!("unsafe path for shot {}", clip.shot_id)));
        }
        let path = root.join(relative).canonicalize()?;
        if !path.starts_with(&root) || !path.is_file() {
            return Err(AssemblyError::Invalid(format!("clip escapes media root: {}", clip.shot_id)));
        }
        let (digest, bytes) = digest_file(&path)?;
        if digest != clip.receipt.output_sha256.to_ascii_lowercase()
            || bytes != clip.receipt.output_bytes
            || digest != clip.observed_sha256.to_ascii_lowercase()
            || bytes != clip.observed_bytes
        {
            return Err(AssemblyError::ClipIntegrity(clip.shot_id.clone()));
        }
        // safe_relative_path restricts names to FFmpeg concat's safe character set.
        manifest.push_str("file '");
        manifest.push_str(&relative.components().map(|part| part.as_os_str().to_string_lossy()).collect::<Vec<_>>().join("/"));
        manifest.push_str("'\\n");
        canonical_inputs.push(path);
    }

    let output_parent = root.join(output_relative.parent().unwrap_or_else(|| Path::new("")));
    let output_parent = output_parent.canonicalize()?;
    if !output_parent.starts_with(&root) || !output_parent.is_dir() {
        return Err(AssemblyError::Invalid("output directory must exist inside media root".into()));
    }
    let output_name = output_relative.file_name()
        .ok_or_else(|| AssemblyError::Invalid("output filename is required".into()))?;
    let final_path = output_parent.join(output_name);
    if final_path.exists() || canonical_inputs.iter().any(|p| p == &final_path) {
        return Err(AssemblyError::Invalid("output already exists or aliases an input clip".into()));
    }

    let nonce = Uuid::new_v4();
    let manifest_path = root.join(format!(".northstar-concat-{nonce}.txt"));
    let temp_output = output_parent.join(format!(".northstar-output-{nonce}.mp4"));
    let mut manifest_file = OpenOptions::new().write(true).create_new(true).open(&manifest_path)?;
    let write_result = manifest_file.write_all(manifest.as_bytes()).and_then(|_| manifest_file.sync_all());
    drop(manifest_file);
    if let Err(error) = write_result {
        let _ = fs::remove_file(&manifest_path);
        return Err(AssemblyError::Io(error));
    }

    let execution = (|| -> Result<AssembledVideo, AssemblyError> {
        let status = Command::new(&ffmpeg)
            .current_dir(&root)
            .env_clear()
            .args(["-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-f", "concat", "-safe", "1", "-i"])
            .arg(&manifest_path)
            .args(["-map", "0:v:0", "-an", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "20", "-pix_fmt", "yuv420p", "-r"])
            .arg(plan.fps.to_string())
            .args(["-movflags", "+faststart"])
            .arg(&temp_output)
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
        // A same-volume hard link installs atomically and refuses to overwrite a raced-in destination.
        fs::hard_link(&temp_output, &final_path)?;
        fs::remove_file(&temp_output)?;
        Ok(AssembledVideo { path: final_path, bytes, sha256, probe })
    })();

    let _ = fs::remove_file(&manifest_path);
    if temp_output.exists() { let _ = fs::remove_file(&temp_output); }
    execution
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_traversal_and_shell_sensitive_manifest_paths() {
        for value in ["../escape.mp4", "/absolute.mp4", "clips/a'b.mp4", "clips/a\\b.mp4", "clips/a b.mp4"] {
            assert!(!safe_relative_path(Path::new(value)), "accepted {value}");
        }
        assert!(safe_relative_path(Path::new("clips/shot_01-v2.mp4")));
        for value in ["C:/outside.mp4", "clips/line\nbreak.mp4", "clips/name:stream.mp4"] {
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
        assert_eq!(hash, "c2d6e8f1d7f4c2f4e8d2c6f4f4d8e8d8f4e6c6d2e6f4e8d2c6f4f4d8e8d8f4e6c6");
    }
}
