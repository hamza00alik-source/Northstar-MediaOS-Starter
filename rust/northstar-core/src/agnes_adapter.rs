//! Optional Agnes Video 2.5 Flash hosted adapter.
//! Disabled unless a user configures a key and explicitly approves hosted processing per job.
//! Only the documented free Flash model ID is accepted; paid model IDs are rejected.
use crate::generation::{ExecutionPolicy, GenerationError, GenerationReceipt, GenerationRequest, RuntimeKind};
use reqwest::blocking::{Client, Response};
use reqwest::redirect::Policy;
use reqwest::Url;
use serde::Deserialize;
use sha2::{Digest, Sha256};
use std::{
    fs::{self, OpenOptions},
    io::{Read, Write},
    path::{Component, Path, PathBuf},
    thread,
    time::{Duration, Instant},
};
use thiserror::Error;

const BASE_URL: &str = "https://apihub.agnes-ai.com";
const FREE_MODEL: &str = "agnes-video-2.5-flash";
const MAX_VIDEO_BYTES: u64 = 1024 * 1024 * 1024;
const MAX_RESPONSE_BYTES: usize = 64 * 1024;

#[derive(Debug, Error)]
pub enum AgnesError {
    #[error("Agnes configuration is invalid: {0}")]
    Configuration(String),
    #[error("generation policy rejected hosted processing: {0}")]
    Policy(#[from] GenerationError),
    #[error("only the free Agnes Video 2.5 Flash model is permitted")]
    PaidOrUnknownModel,
    #[error("Agnes supports text-to-video and reference-image-to-video; keyframe mode is not yet wired")]
    UnsupportedMode,
    #[error("Agnes request is invalid: {0}")]
    InvalidRequest(String),
    #[error("Agnes HTTP request failed: {0}")]
    Http(String),
    #[error("Agnes shared queue is currently full; no task was created")]
    QueueFull,
    #[error("Agnes task failed: {0}")]
    TaskFailed(String),
    #[error("Agnes task exceeded the configured wait limit")]
    Timeout,
    #[error("Agnes response is invalid: {0}")]
    Response(String),
    #[error("returned video URL is not an acceptable HTTPS URL")]
    UnsafeDownloadUrl,
    #[error("output path is unsafe or already exists")]
    UnsafeOutputPath,
    #[error("video download failed: {0}")]
    Download(String),
    #[error("video exceeds the 1 GiB safety limit")]
    DownloadTooLarge,
    #[error("video file validation failed: {0}")]
    Media(String),
    #[error("output file verification failed: {0}")]
    Artifact(String),
}

#[derive(Debug, Clone, PartialEq)]
pub struct AgnesGenerationResult {
    pub task_id: String,
    pub receipt: GenerationReceipt,
    pub output_path: PathBuf,
}

#[derive(Deserialize)]
struct SubmitResponse {
    id: Option<String>,
    task_id: Option<String>,
    video_id: Option<String>,
}

#[derive(Deserialize)]
struct PollResponse {
    status: String,
    video_url: Option<String>,
    error: Option<String>,
    message: Option<String>,
}

pub struct AgnesVideoClient {
    api_key: String,
    client: Client,
    poll_interval: Duration,
    max_wait: Duration,
    ffprobe_executable: PathBuf,
}

impl AgnesVideoClient {
    /// Reads AGNES_API_KEY from the app's environment. Never logs or returns the key.
    pub fn from_env(
        ffprobe_executable: PathBuf,
        poll_interval: Duration,
        max_wait: Duration,
    ) -> Result<Self, AgnesError> {
        let key = std::env::var("AGNES_API_KEY")
            .map_err(|_| AgnesError::Configuration("AGNES_API_KEY is not configured".into()))?;
        Self::new(key, ffprobe_executable, poll_interval, max_wait)
    }

    pub fn new(
        api_key: String,
        ffprobe_executable: PathBuf,
        poll_interval: Duration,
        max_wait: Duration,
    ) -> Result<Self, AgnesError> {
        if api_key.trim().is_empty() || api_key.contains('\n') || api_key.contains('\r') {
            return Err(AgnesError::Configuration("API key is empty or malformed".into()));
        }
        if !ffprobe_executable.is_absolute() || !ffprobe_executable.is_file() {
            return Err(AgnesError::Configuration("ffprobe must be an absolute path to an existing executable".into()));
        }
        if poll_interval < Duration::from_secs(5) || poll_interval > Duration::from_secs(120) {
            return Err(AgnesError::Configuration("poll interval must be 5–120 seconds".into()));
        }
        if max_wait.is_zero() || max_wait > Duration::from_secs(900) {
            return Err(AgnesError::Configuration("maximum wait must be 1–900 seconds".into()));
        }
        let client = Client::builder()
            .connect_timeout(Duration::from_secs(20))
            .timeout(Duration::from_secs(90))
            .redirect(Policy::custom(|attempt| {
                let url = attempt.url();
                let host = url.host_str().unwrap_or_default().to_ascii_lowercase();
                let blocked_suffixes = [".local", ".localhost", ".internal", ".test", ".example", ".invalid", ".home.arpa"];
                let safe_host = !host.is_empty()
                    && host != "localhost"
                    && !blocked_suffixes.iter().any(|suffix| host.ends_with(suffix))
                    && host.parse::<std::net::IpAddr>().is_err();
                if url.scheme() == "https" && safe_host && attempt.previous().len() < 3 {
                    attempt.follow()
                } else {
                    attempt.stop()
                }
            }))
            .build()
            .map_err(|e| AgnesError::Configuration(e.to_string()))?;
        Ok(Self { api_key, client, poll_interval, max_wait, ffprobe_executable })
    }

    /// Submits one text-to-video task. This call sends the prompt to Agnes.
    /// The per-job policy must explicitly approve hosted processing and cost.
    pub fn generate_text_video(
        &self,
        request: &GenerationRequest,
        policy: &ExecutionPolicy,
        artifact_root: &Path,
        output_relative_path: &str,
    ) -> Result<AgnesGenerationResult, AgnesError> {
        self.validate_common(request, policy)?;
        if request.modality != crate::generation::GenerationModality::TextToVideo {
            return Err(AgnesError::UnsupportedMode);
        }
        let ratio = aspect_ratio(request.width, request.height)?;
        let mut body = serde_json::json!({
            "model": FREE_MODEL,
            "prompt": request.prompt,
            "mode": "text",
            "seconds": request.duration_seconds.to_string(),
            "size": "720P",
            "aspect_ratio": ratio
        });
        if let Some(seed) = request.seed { body["seed"] = serde_json::json!(seed); }
        self.submit_and_collect(request, policy, artifact_root, output_relative_path, body)
    }

    /// Generate a shot using up to five public HTTPS reference images.
    /// Reference images are sent to Agnes; callers must obtain rights and per-job consent.
    pub fn generate_reference_video(
        &self,
        request: &GenerationRequest,
        policy: &ExecutionPolicy,
        artifact_root: &Path,
        output_relative_path: &str,
        image_urls: &[String],
    ) -> Result<AgnesGenerationResult, AgnesError> {
        self.validate_common(request, policy)?;
        if request.modality != crate::generation::GenerationModality::ImageToVideo {
            return Err(AgnesError::UnsupportedMode);
        }
        if image_urls.is_empty() || image_urls.len() > 5 {
            return Err(AgnesError::InvalidRequest("Flash reference mode requires 1–5 images".into()));
        }
        for url in image_urls { validate_public_image_url(url)?; }
        let ratio = aspect_ratio(request.width, request.height)?;
        let refs = image_urls.iter().enumerate()
            .map(|(index, _)| format!("<Picture {}>", index + 1))
            .collect::<Vec<_>>()
            .join(", ");
        let prompt = format!(
            "Use these visual references for character identity, appearance, costume and style: {refs}. Preserve the same recognizable identity throughout the shot. {}",
            request.prompt
        );
        let mut body = serde_json::json!({
            "model": FREE_MODEL,
            "prompt": prompt,
            "mode": "reference",
            "seconds": request.duration_seconds.to_string(),
            "size": "720P",
            "aspect_ratio": ratio,
            "images": image_urls
        });
        if let Some(seed) = request.seed { body["seed"] = serde_json::json!(seed); }
        self.submit_and_collect(request, policy, artifact_root, output_relative_path, body)
    }

    fn validate_common(
        &self,
        request: &GenerationRequest,
        policy: &ExecutionPolicy,
    ) -> Result<(), AgnesError> {
        request.validate()?;
        policy.authorize()?;
        if policy.runtime != RuntimeKind::Hosted {
            return Err(AgnesError::InvalidRequest("runtime must be hosted".into()));
        }
        if request.model_id != FREE_MODEL { return Err(AgnesError::PaidOrUnknownModel); }
        if !(4..=12).contains(&request.duration_seconds) {
            return Err(AgnesError::InvalidRequest("Agnes Flash supports 4–12 second clips".into()));
        }
        Ok(())
    }

    fn submit_and_collect(
        &self,
        request: &GenerationRequest,
        policy: &ExecutionPolicy,
        artifact_root: &Path,
        output_relative_path: &str,
        body: serde_json::Value,
    ) -> Result<AgnesGenerationResult, AgnesError> {
        // Re-check policy immediately before any hosted side effect.
        self.validate_common(request, policy)?;
        let output_rel = safe_relative_path(output_relative_path)?;
        let root = artifact_root.canonicalize()
            .map_err(|e| AgnesError::Configuration(format!("artifact root: {e}")))?;
        let output_path = root.join(output_rel);
        let parent = output_path.parent().ok_or(AgnesError::UnsafeOutputPath)?;
        fs::create_dir_all(parent).map_err(|e| AgnesError::Configuration(e.to_string()))?;
        let canonical_parent = parent.canonicalize().map_err(|e| AgnesError::Configuration(e.to_string()))?;
        if !canonical_parent.starts_with(&root) || output_path.exists() {
            return Err(AgnesError::UnsafeOutputPath);
        }
        let output_path = canonical_parent.join(output_path.file_name().ok_or(AgnesError::UnsafeOutputPath)?);
        let partial_path = output_path.with_extension("mp4.part");
        if partial_path.exists() { return Err(AgnesError::UnsafeOutputPath); }

        let submitted = self.client.post(format!("{BASE_URL}/v1/videos"))
            .bearer_auth(&self.api_key)
            .json(&body)
            .send()
            .map_err(|e| AgnesError::Http(e.to_string()))?;
        if submitted.status().as_u16() == 503 { return Err(AgnesError::QueueFull); }
        let submitted: SubmitResponse = checked_json(submitted)?;
        let task_id = submitted.video_id.or(submitted.task_id).or(submitted.id)
            .filter(|v| !v.trim().is_empty())
            .ok_or_else(|| AgnesError::Response("submit response did not include a task ID".into()))?;

        let video_url = self.poll_until_complete(&task_id)?;
        let (digest, downloaded_bytes) = match self.download_video(&video_url, &partial_path, &output_path) {
            Ok(result) => result,
            Err(error) => { let _ = fs::remove_file(&partial_path); return Err(error); }
        };
        let metadata = fs::metadata(&output_path).map_err(|e| AgnesError::Artifact(e.to_string()))?;
        if metadata.len() != downloaded_bytes {
            let _ = fs::remove_file(&output_path);
            return Err(AgnesError::Artifact("downloaded byte count changed on disk".into()));
        }
        let probe = match self.probe_video(&output_path) {
            Ok(probe) => probe,
            Err(error) => { let _ = fs::remove_file(&output_path); return Err(error); }
        };
        let requested_ratio = f64::from(request.width) / f64::from(request.height);
        let actual_ratio = f64::from(probe.width) / f64::from(probe.height);
        if (actual_ratio - requested_ratio).abs() > 0.025
            || !(1.0..=60.0).contains(&probe.fps)
            || (probe.duration - f64::from(request.duration_seconds)).abs() > 1.0
        {
            let _ = fs::remove_file(&output_path);
            return Err(AgnesError::Media(format!(
                "actual output metadata differs from request: {}x{}, {:.2} fps, {:.2}s",
                probe.width, probe.height, probe.fps, probe.duration
            )));
        }
        let receipt = GenerationReceipt {
            schema_version: 1,
            request_id: request.request_id.clone(),
            model_id: FREE_MODEL.into(),
            model_revision: "provider-managed".into(),
            output_sha256: digest,
            output_bytes: metadata.len(),
            duration_seconds: probe.duration as f32,
            width: probe.width as u16,
            height: probe.height as u16,
            fps: probe.fps.round() as u16,
            runtime: RuntimeKind::Hosted,
            publication_allowed: false,
            training_allowed: false,
        };
        receipt.validate()?;
        Ok(AgnesGenerationResult { task_id, receipt, output_path })
    }

    fn poll_until_complete(&self, task_id: &str) -> Result<String, AgnesError> {
        let started = Instant::now();
        loop {
            if started.elapsed() >= self.max_wait { return Err(AgnesError::Timeout); }
            let response = self.client.get(format!("{BASE_URL}/agnesapi"))
                .bearer_auth(&self.api_key)
                .query(&[("video_id", task_id), ("model_name", FREE_MODEL)])
                .send()
                .map_err(|e| AgnesError::Http(e.to_string()))?;
            let poll: PollResponse = checked_json(response)?;
            match poll.status.to_ascii_lowercase().as_str() {
                "completed" | "success" | "succeeded" => {
                    return poll.video_url.filter(|v| !v.trim().is_empty())
                        .ok_or_else(|| AgnesError::Response("completed task has no video_url".into()));
                }
                "failed" | "error" | "cancelled" => {
                    return Err(AgnesError::TaskFailed(poll.error.or(poll.message).unwrap_or_else(|| "provider reported failure".into())));
                }
                _ => thread::sleep(self.poll_interval),
            }
        }
    }

    fn download_video(&self, url: &str, partial: &Path, final_path: &Path) -> Result<(String, u64), AgnesError> {
        let parsed = Url::parse(url).map_err(|_| AgnesError::UnsafeDownloadUrl)?;
        let host = parsed.host_str().unwrap_or_default().to_ascii_lowercase();
        if parsed.scheme() != "https" || host.is_empty() || host == "localhost"
            || host.ends_with(".local") || host.parse::<std::net::IpAddr>().is_ok()
            || !parsed.username().is_empty() || parsed.password().is_some()
        {
            return Err(AgnesError::UnsafeDownloadUrl);
        }
        let mut response = self.client.get(parsed).send().map_err(|e| AgnesError::Download(e.to_string()))?;
        if !response.status().is_success() {
            return Err(AgnesError::Download(format!("HTTP {}", response.status())));
        }
        if response.content_length().is_some_and(|n| n > MAX_VIDEO_BYTES) {
            return Err(AgnesError::DownloadTooLarge);
        }
        let mut file = OpenOptions::new().write(true).create_new(true).open(partial)
            .map_err(|e| AgnesError::Download(e.to_string()))?;
        let mut hasher = Sha256::new();
        let mut total = 0u64;
        let mut buffer = [0u8; 64 * 1024];
        loop {
            let count = response.read(&mut buffer).map_err(|e| AgnesError::Download(e.to_string()))?;
            if count == 0 { break; }
            total = total.saturating_add(count as u64);
            if total > MAX_VIDEO_BYTES {
                let _ = fs::remove_file(partial);
                return Err(AgnesError::DownloadTooLarge);
            }
            hasher.update(&buffer[..count]);
            file.write_all(&buffer[..count]).map_err(|e| AgnesError::Download(e.to_string()))?;
        }
        file.flush().map_err(|e| AgnesError::Download(e.to_string()))?;
        file.sync_all().map_err(|e| AgnesError::Download(e.to_string()))?;
        drop(file);
        if total == 0 {
            let _ = fs::remove_file(partial);
            return Err(AgnesError::Download("empty video file".into()));
        }
        fs::rename(partial, final_path).map_err(|e| AgnesError::Download(e.to_string()))?;
        let digest = format!("{:x}", hasher.finalize());
        Ok((digest, total))
    }

    fn probe_video(&self, path: &Path) -> Result<VideoMetadata, AgnesError> {
        let probe = crate::media_probe::probe_video(
            &self.ffprobe_executable,
            path,
            Duration::from_secs(120),
        ).map_err(|e| AgnesError::Media(e.to_string()))?;
        Ok(VideoMetadata {
            width: probe.width,
            height: probe.height,
            fps: probe.fps_num as f64 / probe.fps_den as f64,
            duration: probe.duration_seconds,
        })
    }
}

#[derive(Debug, Clone, Copy)]
struct VideoMetadata { width: u32, height: u32, fps: f64, duration: f64 }

fn parse_rate(value: &str) -> Option<f64> {
    let (n, d) = value.split_once('/')?;
    let n = n.parse::<f64>().ok()?;
    let d = d.parse::<f64>().ok()?;
    if !n.is_finite() || !d.is_finite() || d <= 0.0 { return None; }
    Some(n / d)
}

fn checked_json<T: for<'de> Deserialize<'de>>(response: Response) -> Result<T, AgnesError> {
    if !response.status().is_success() {
        let status = response.status();
        let body = response.text().unwrap_or_default();
        return Err(AgnesError::Http(format!("HTTP {status}: {}", body.chars().take(1000).collect::<String>())));
    }
    let bytes = response.bytes().map_err(|e| AgnesError::Http(e.to_string()))?;
    if bytes.len() > MAX_RESPONSE_BYTES { return Err(AgnesError::Response("response exceeded 64 KiB".into())); }
    serde_json::from_slice(&bytes).map_err(|e| AgnesError::Response(e.to_string()))
}

fn aspect_ratio(width: u16, height: u16) -> Result<&'static str, AgnesError> {
    if width == 0 || height == 0 { return Err(AgnesError::InvalidRequest("dimensions must be non-zero".into())); }
    let ratio = f64::from(width) / f64::from(height);
    let candidates = [
        (21.0 / 9.0, "21:9"), (16.0 / 9.0, "16:9"), (4.0 / 3.0, "4:3"),
        (1.0, "1:1"), (3.0 / 4.0, "3:4"), (9.0 / 16.0, "9:16"),
    ];
    candidates.iter().find(|(r, _)| (ratio - r).abs() < 0.015)
        .map(|(_, name)| *name)
        .ok_or_else(|| AgnesError::InvalidRequest("aspect ratio must be 21:9, 16:9, 4:3, 1:1, 3:4 or 9:16".into()))
}

fn validate_public_image_url(value: &str) -> Result<(), AgnesError> {
    let parsed = Url::parse(value).map_err(|_| AgnesError::UnsafeDownloadUrl)?;
    let host = parsed.host_str().unwrap_or_default().to_ascii_lowercase();
    let blocked_suffixes = [".local", ".localhost", ".internal", ".test", ".example", ".invalid", ".home.arpa"];
    if parsed.scheme() != "https"
        || host.is_empty()
        || host == "localhost"
        || blocked_suffixes.iter().any(|suffix| host.ends_with(suffix))
        || host.parse::<std::net::IpAddr>().is_ok()
        || !parsed.username().is_empty()
        || parsed.password().is_some()
    {
        return Err(AgnesError::UnsafeDownloadUrl);
    }
    Ok(())
}

fn safe_relative_path(value: &str) -> Result<PathBuf, AgnesError> {
    let path = Path::new(value);
    if value.trim().is_empty() || path.is_absolute()
        || path.components().any(|c| !matches!(c, Component::Normal(_)))
        || path.extension().and_then(|e| e.to_str()) != Some("mp4")
    {
        return Err(AgnesError::UnsafeOutputPath);
    }
    Ok(path.to_path_buf())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reference_images_require_public_https_urls() {
        assert!(validate_public_image_url("https://images.example.org/character.png").is_ok());
        assert!(validate_public_image_url("http://images.example.org/character.png").is_err());
        assert!(validate_public_image_url("file:///tmp/character.png").is_err());
        assert!(validate_public_image_url("https://127.0.0.1/character.png").is_err());
        assert!(validate_public_image_url("https://localhost/character.png").is_err());
    }

    #[test]
    fn accepts_only_documented_aspect_ratios() {
        assert_eq!(aspect_ratio(1280, 720).unwrap(), "16:9");
        assert_eq!(aspect_ratio(720, 1280).unwrap(), "9:16");
        assert!(aspect_ratio(1000, 700).is_err());
    }

    #[test]
    fn output_path_must_be_relative_mp4() {
        assert!(safe_relative_path("../escape.mp4").is_err());
        assert!(safe_relative_path("/tmp/clip.mp4").is_err());
        assert!(safe_relative_path("clips/shot.mp4").is_ok());
        assert!(safe_relative_path("clips/shot.mov").is_err());
    }

    #[test]
    fn hosted_adapter_rejects_missing_external_consent_before_network() {
        use crate::generation::{GenerationModality, RuntimeKind};
        use tempfile::tempdir;
        let dir = tempdir().unwrap();
        let ffprobe = dir.path().join("ffprobe");
        std::fs::write(&ffprobe, b"test executable placeholder").unwrap();
        let client = AgnesVideoClient::new(
            "test-key".into(), ffprobe, Duration::from_secs(5), Duration::from_secs(10)
        ).unwrap();
        let request = GenerationRequest {
            schema_version: 1, request_id: "r1".into(), model_id: FREE_MODEL.into(),
            model_revision: "provider-managed".into(), modality: GenerationModality::TextToVideo,
            prompt: "A quiet landscape".into(), negative_prompt: None, duration_seconds: 4,
            width: 1280, height: 720, fps: 24, seed: None,
        };
        let policy = ExecutionPolicy {
            runtime: RuntimeKind::Hosted, model_enabled: true, generation_allowed: true,
            license_reviewed: true, cost_approved: true, external_generation_confirmed: false,
        };
        assert!(matches!(
            client.generate_text_video(&request, &policy, dir.path(), "clip.mp4"),
            Err(AgnesError::Policy(GenerationError::ExternalConfirmationRequired))
        ));
    }

    #[test]
    fn hosted_adapter_rejects_paid_model_before_network() {
        use crate::generation::{GenerationModality, RuntimeKind};
        use tempfile::tempdir;
        let dir = tempdir().unwrap();
        let ffprobe = dir.path().join("ffprobe");
        std::fs::write(&ffprobe, b"test executable placeholder").unwrap();
        let client = AgnesVideoClient::new(
            "test-key".into(), ffprobe, Duration::from_secs(5), Duration::from_secs(10)
        ).unwrap();
        let request = GenerationRequest {
            schema_version: 1, request_id: "r2".into(), model_id: "agnes-video-2.5".into(),
            model_revision: "provider-managed".into(), modality: GenerationModality::TextToVideo,
            prompt: "A quiet landscape".into(), negative_prompt: None, duration_seconds: 4,
            width: 1280, height: 720, fps: 24, seed: None,
        };
        let policy = ExecutionPolicy {
            runtime: RuntimeKind::Hosted, model_enabled: true, generation_allowed: true,
            license_reviewed: true, cost_approved: true, external_generation_confirmed: true,
        };
        assert!(matches!(
            client.generate_text_video(&request, &policy, dir.path(), "clip.mp4"),
            Err(AgnesError::PaidOrUnknownModel)
        ));
    }

    #[test]
    fn rejects_paid_model_identifiers_by_constant_guard() {
        assert_ne!(FREE_MODEL, "agnes-video-2.5");
    }
}
