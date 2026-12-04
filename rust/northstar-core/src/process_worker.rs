//! Opt-in, local process adapter for trusted inference worker executables.
//! Uses a JSON-lines-style one-shot contract over stdin/stdout; never invokes a shell.
//! This is an execution transport, not a model implementation.
use crate::generation::{ExecutionPolicy, GenerationReceipt, GenerationRequest, RuntimeKind};
use crate::media_probe::{probe_video, validate_probe_against_receipt, MediaProbeError};
use crate::generation_adapter::{
    validate_worker_response, verify_output_artifact, AdapterError, GenerationAdapter,
    RuntimeCapabilities, VerifiedArtifact, WorkerResponse,
};
use serde::Serialize;
use std::{
    ffi::OsString,
    fs,
    io::{Read, Write},
    path::{Component, Path, PathBuf},
    process::{Command, Stdio},
    thread,
    time::{Duration, Instant},
};
use thiserror::Error;

const PROTOCOL_VERSION: u16 = 1;
const MAX_INPUT_BYTES: usize = 64 * 1024;
const MAX_STDOUT_BYTES: u64 = 64 * 1024;
const MAX_STDERR_BYTES: u64 = 16 * 1024;

#[derive(Debug, Error)]
pub enum ProcessWorkerError {
    #[error("invalid worker configuration: {0}")]
    Configuration(String),
    #[error("adapter rejected the request: {0}")]
    Adapter(#[from] AdapterError),
    #[error("worker process could not start: {0}")]
    Spawn(String),
    #[error("worker process timed out")]
    Timeout,
    #[error("worker process exited unsuccessfully: {0}")]
    Exit(String),
    #[error("worker output exceeded the configured protocol limit")]
    OutputTooLarge,
    #[error("worker protocol response is invalid: {0}")]
    Protocol(String),
    #[error("worker reported failure ({code}): retryable={retryable}")]
    WorkerFailed { code: String, retryable: bool },
    #[error("worker output path is not a safe relative path")]
    UnsafeOutputPath,
    #[error("worker receipt does not describe the submitted request")]
    ReceiptMismatch,
    #[error("worker I/O thread failed: {0}")]
    Thread(String),
    #[error(transparent)]
    MediaProbe(#[from] MediaProbeError),
    #[error("generated video failed media validation: {0}")]
    MediaProbe(String),
}

#[derive(Debug, Clone)]
pub struct LocalProcessWorker {
    /// Absolute path to a trusted, operator-installed executable. Never sourced from a job.
    pub executable: PathBuf,
    /// Fixed arguments supplied by the operator, not by the generation request.
    pub args: Vec<OsString>,
    /// Existing, trusted working directory.
    pub working_directory: PathBuf,
    /// Absolute path to the trusted ffprobe executable used for video validation.
    pub ffprobe_executable: PathBuf,
    /// Hard wall-clock limit for the whole worker process.
    pub timeout: Duration,
    pub capabilities: RuntimeCapabilities,
}

#[derive(Debug, Clone, PartialEq)]
pub struct ProcessWorkerResult {
    pub receipt: GenerationReceipt,
    pub artifact: VerifiedArtifact,
    pub worker_id: String,
}

struct ProcessAdapter<'a>(&'a RuntimeCapabilities);
impl GenerationAdapter for ProcessAdapter<'_> {
    fn capabilities(&self) -> &RuntimeCapabilities { self.0 }
    fn runtime_kind(&self) -> RuntimeKind { RuntimeKind::Local }
}

#[derive(Serialize)]
struct GenerateEnvelope<'a> {
    message_type: &'static str,
    protocol_version: u16,
    request: &'a GenerationRequest,
    policy: &'a ExecutionPolicy,
}

fn read_capped<R: Read>(mut reader: R, limit: u64) -> std::io::Result<(Vec<u8>, bool)> {
    let mut retained = Vec::with_capacity((limit as usize).min(8192));
    let mut overflow = false;
    let mut total = 0u64;
    let mut buffer = [0u8; 4096];
    loop {
        let count = reader.read(&mut buffer)?;
        if count == 0 { break; }
        let remaining = limit.saturating_sub(total);
        let keep = remaining.min(count as u64) as usize;
        retained.extend_from_slice(&buffer[..keep]);
        total = total.saturating_add(count as u64);
        if keep < count { overflow = true; }
    }
    Ok((retained, overflow))
}

fn safe_relative_output(value: &str) -> Result<PathBuf, ProcessWorkerError> {
    let path = Path::new(value);
    if value.trim().is_empty()
        || path.is_absolute()
        || path.components().any(|part| !matches!(part, Component::Normal(_)))
    {
        return Err(ProcessWorkerError::UnsafeOutputPath);
    }
    Ok(path.to_path_buf())
}



fn parse_frame_rate(value: &str) -> Option<f64> {
    let (n, d) = value.split_once('/')?;
    let n = n.parse::<f64>().ok()?;
    let d = d.parse::<f64>().ok()?;
    if !n.is_finite() || !d.is_finite() || d <= 0.0 { return None; }
    Some(n / d)
}

/// Verify the actual container and stream metadata independently of the worker receipt.
fn probe_video(
    ffprobe: &Path,
    video: &Path,
    request: &GenerationRequest,
    receipt: &GenerationReceipt,
    timeout: Duration,
) -> Result<(), ProcessWorkerError> {
    let mut child = Command::new(ffprobe)
        .args(["-v", "error", "-show_entries",
            "format=format_name,duration:stream=codec_type,codec_name,width,height,r_frame_rate",
            "-of", "json"])
        .arg(video)
        .env_clear()
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| ProcessWorkerError::MediaProbe(format!("could not start ffprobe: {e}")))?;
    let stdout = child.stdout.take().ok_or_else(|| ProcessWorkerError::MediaProbe("ffprobe stdout unavailable".into()))?;
    let stderr = child.stderr.take().ok_or_else(|| ProcessWorkerError::MediaProbe("ffprobe stderr unavailable".into()))?;
    let out_thread = thread::spawn(move || read_capped(stdout, 128 * 1024));
    let err_thread = thread::spawn(move || read_capped(stderr, 16 * 1024));
    let started = Instant::now();
    let status = loop {
        match child.try_wait() {
            Ok(Some(status)) => break status,
            Ok(None) if started.elapsed() < timeout => thread::sleep(Duration::from_millis(20)),
            Ok(None) => {
                let _ = child.kill(); let _ = child.wait();
                let _ = out_thread.join(); let _ = err_thread.join();
                return Err(ProcessWorkerError::MediaProbe("ffprobe timed out".into()));
            }
            Err(e) => {
                let _ = child.kill(); let _ = child.wait();
                let _ = out_thread.join(); let _ = err_thread.join();
                return Err(ProcessWorkerError::MediaProbe(format!("ffprobe wait failed: {e}")));
            }
        }
    };
    let (stdout, stdout_overflow) = out_thread.join()
        .map_err(|_| ProcessWorkerError::Thread("ffprobe stdout reader panicked".into()))?
        .map_err(|e| ProcessWorkerError::MediaProbe(e.to_string()))?;
    let (stderr, stderr_overflow) = err_thread.join()
        .map_err(|_| ProcessWorkerError::Thread("ffprobe stderr reader panicked".into()))?
        .map_err(|e| ProcessWorkerError::MediaProbe(e.to_string()))?;
    if stdout_overflow || stderr_overflow {
        return Err(ProcessWorkerError::MediaProbe("ffprobe output exceeded limits".into()));
    }
    if !status.success() {
        return Err(ProcessWorkerError::MediaProbe(String::from_utf8_lossy(&stderr).chars().take(1000).collect()));
    }
    let data: serde_json::Value = serde_json::from_slice(&stdout)
        .map_err(|e| ProcessWorkerError::MediaProbe(format!("invalid ffprobe JSON: {e}")))?;
    let format = data.get("format").ok_or_else(|| ProcessWorkerError::MediaProbe("missing container metadata".into()))?;
    let container = format.get("format_name").and_then(|v| v.as_str()).unwrap_or("");
    if !container.split(',').any(|name| matches!(name, "mp4" | "mov" | "3gp" | "3g2" | "mj2")) {
        return Err(ProcessWorkerError::MediaProbe("output is not an MP4-family video container".into()));
    }
    let duration = format.get("duration").and_then(|v| v.as_str())
        .and_then(|v| v.parse::<f64>().ok())
        .ok_or_else(|| ProcessWorkerError::MediaProbe("invalid media duration".into()))?;
    let stream = data.get("streams").and_then(|v| v.as_array())
        .and_then(|streams| streams.iter().find(|s| s.get("codec_type").and_then(|v| v.as_str()) == Some("video")))
        .ok_or_else(|| ProcessWorkerError::MediaProbe("no video stream found".into()))?;
    let codec = stream.get("codec_name").and_then(|v| v.as_str()).unwrap_or("");
    let width = stream.get("width").and_then(|v| v.as_u64()).unwrap_or(0);
    let height = stream.get("height").and_then(|v| v.as_u64()).unwrap_or(0);
    let fps = parse_frame_rate(stream.get("r_frame_rate").and_then(|v| v.as_str()).unwrap_or(""))
        .ok_or_else(|| ProcessWorkerError::MediaProbe("invalid video frame rate".into()))?;
    if codec.is_empty() || width != u64::from(receipt.width) || height != u64::from(receipt.height)
        || (fps - f64::from(receipt.fps)).abs() > 0.15
        || !duration.is_finite() || duration <= 0.0
        || (duration - f64::from(receipt.duration_seconds)).abs() > 0.75
        || duration > f64::from(request.duration_seconds) + 0.75
    {
        return Err(ProcessWorkerError::MediaProbe(format!(
            "metadata mismatch: codec={codec}, dimensions={width}x{height}, fps={fps:.3}, duration={duration:.3}"
        )));
    }
    Ok(())
}

impl LocalProcessWorker {
    fn validate_configuration(&self) -> Result<(PathBuf, PathBuf, PathBuf), ProcessWorkerError> {
        if self.timeout.is_zero() || self.timeout > Duration::from_secs(24 * 60 * 60) {
            return Err(ProcessWorkerError::Configuration("timeout must be between 1 millisecond and 24 hours".into()));
        }
        let executable = self.executable.canonicalize()
            .map_err(|e| ProcessWorkerError::Configuration(format!("executable: {e}")))?;
        let metadata = fs::metadata(&executable)
            .map_err(|e| ProcessWorkerError::Configuration(format!("executable metadata: {e}")))?;
        if !metadata.is_file() {
            return Err(ProcessWorkerError::Configuration("executable must be a regular file".into()));
        }
        if !self.executable.is_absolute() {
            return Err(ProcessWorkerError::Configuration("executable path must be absolute".into()));
        }
        let ffprobe = self.ffprobe_executable.canonicalize()
            .map_err(|e| ProcessWorkerError::Configuration(format!("ffprobe executable: {e}")))?;
        if !self.ffprobe_executable.is_absolute() || !ffprobe.is_file() {
            return Err(ProcessWorkerError::Configuration("ffprobe must be an absolute path to a regular file".into()));
        }
        let working = self.working_directory.canonicalize()
            .map_err(|e| ProcessWorkerError::Configuration(format!("working directory: {e}")))?;
        if !working.is_dir() {
            return Err(ProcessWorkerError::Configuration("working directory must be a directory".into()));
        }
        if self.capabilities.runtime_id.trim().is_empty() {
            return Err(ProcessWorkerError::Configuration("runtime_id must not be empty".into()));
        }
        Ok((executable, working, ffprobe))
    }

    /// Run one local request. The child receives a single JSON object on stdin and
    /// must write exactly one WorkerResponse JSON object to stdout. Diagnostics go
    /// to stderr. The output path in a Completed response is relative to artifact_root.
    pub fn execute(
        &self,
        request: &GenerationRequest,
        policy: &ExecutionPolicy,
        artifact_root: &Path,
    ) -> Result<ProcessWorkerResult, ProcessWorkerError> {
        ProcessAdapter(&self.capabilities).validate_request(request, policy)?;
        if policy.runtime != RuntimeKind::Local {
            return Err(ProcessWorkerError::Configuration("only local runtime is supported".into()));
        }
        let (executable, working, ffprobe) = self.validate_configuration()?;
        let root = artifact_root.canonicalize()
            .map_err(|e| ProcessWorkerError::Configuration(format!("artifact root: {e}")))?;

        let envelope = GenerateEnvelope {
            message_type: "generate",
            protocol_version: PROTOCOL_VERSION,
            request,
            policy,
        };
        let input = serde_json::to_vec(&envelope)
            .map_err(|e| ProcessWorkerError::Protocol(e.to_string()))?;
        if input.len() > MAX_INPUT_BYTES {
            return Err(ProcessWorkerError::Configuration("serialized request exceeds 64 KiB".into()));
        }

        let mut command = Command::new(executable);
        command.args(&self.args)
            .current_dir(working)
            .env_clear()
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        let mut child = command.spawn()
            .map_err(|e| ProcessWorkerError::Spawn(e.to_string()))?;
        let mut stdin = child.stdin.take()
            .ok_or_else(|| ProcessWorkerError::Spawn("stdin pipe unavailable".into()))?;
        let mut stdout = child.stdout.take()
            .ok_or_else(|| ProcessWorkerError::Spawn("stdout pipe unavailable".into()))?;
        let mut stderr = child.stderr.take()
            .ok_or_else(|| ProcessWorkerError::Spawn("stderr pipe unavailable".into()))?;

        let writer = thread::spawn(move || -> std::io::Result<()> {
            stdin.write_all(&input)?;
            stdin.flush()?;
            drop(stdin);
            Ok(())
        });
        let out_reader = thread::spawn(move || read_capped(&mut stdout, MAX_STDOUT_BYTES));
        let err_reader = thread::spawn(move || read_capped(&mut stderr, MAX_STDERR_BYTES));

        let started = Instant::now();
        let status = loop {
            match child.try_wait().map_err(|e| ProcessWorkerError::Spawn(e.to_string()))? {
                Some(status) => break status,
                None if started.elapsed() >= self.timeout => {
                    let _ = child.kill();
                    let _ = child.wait();
                    let _ = writer.join();
                    let _ = out_reader.join();
                    let _ = err_reader.join();
                    return Err(ProcessWorkerError::Timeout);
                }
                None => thread::sleep(Duration::from_millis(25)),
            }
        };

        writer.join().map_err(|_| ProcessWorkerError::Thread("stdin writer panicked".into()))?
            .map_err(|e| ProcessWorkerError::Thread(format!("stdin write: {e}")))?;
        let (stdout, stdout_overflow) = out_reader.join()
            .map_err(|_| ProcessWorkerError::Thread("stdout reader panicked".into()))?
            .map_err(|e| ProcessWorkerError::Thread(format!("stdout read: {e}")))?;
        let (stderr, stderr_overflow) = err_reader.join()
            .map_err(|_| ProcessWorkerError::Thread("stderr reader panicked".into()))?
            .map_err(|e| ProcessWorkerError::Thread(format!("stderr read: {e}")))?;
        if stdout_overflow || stderr_overflow {
            return Err(ProcessWorkerError::OutputTooLarge);
        }
        if !status.success() {
            return Err(ProcessWorkerError::Exit(String::from_utf8_lossy(&stderr).into_owned()));
        }

        let response: WorkerResponse = serde_json::from_slice(&stdout)
            .map_err(|e| ProcessWorkerError::Protocol(e.to_string()))?;
        validate_worker_response(&response, &request.request_id)?;
        let (receipt, relative_output, worker_id) = match response {
            WorkerResponse::Completed { receipt, output_path, .. } => (receipt, output_path, "local-process".to_string()),
            WorkerResponse::Failed { error_code, retryable, .. } => {
                return Err(ProcessWorkerError::WorkerFailed { code: error_code, retryable });
            }
            _ => return Err(ProcessWorkerError::Protocol("worker must return Completed or Failed".into())),
        };

        if receipt.runtime != RuntimeKind::Local
            || receipt.model_id != request.model_id
            || receipt.model_revision != request.model_revision
            || receipt.width != request.width
            || receipt.height != request.height
            || receipt.fps != request.fps
            || receipt.request_id != request.request_id
            || receipt.duration_seconds > f32::from(request.duration_seconds) + 0.5
        {
            return Err(ProcessWorkerError::ReceiptMismatch);
        }
        let relative = safe_relative_output(&relative_output)?;
        let output = root.join(relative);
        let artifact = verify_output_artifact(&root, &output, &receipt)?;
        if matches!(request.modality, crate::generation::GenerationModality::TextToVideo | crate::generation::GenerationModality::ImageToVideo) {
            probe_video(&self.ffprobe_executable, &artifact.canonical_path, request, &receipt, self.timeout.min(Duration::from_secs(600)))?;
        }
        Ok(ProcessWorkerResult { receipt, artifact, worker_id })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_absolute_and_traversal_output_paths() {
        assert!(safe_relative_output("../escape.mp4").is_err());
        assert!(safe_relative_output("/tmp/escape.mp4").is_err());
        assert!(safe_relative_output("clips/shot.mp4").is_ok());
    }

    #[test]
    fn request_envelope_is_stable_json_protocol() {
        let request = GenerationRequest {
            schema_version: 1, request_id: "r-1".into(), model_id: "m".into(),
            model_revision: "rev".into(), modality: crate::generation::GenerationModality::TextToVideo,
            prompt: "test".into(), negative_prompt: None, duration_seconds: 2,
            width: 320, height: 320, fps: 12, seed: Some(1),
        };
        let policy = ExecutionPolicy {
            runtime: RuntimeKind::Local, model_enabled: true, generation_allowed: true,
            license_reviewed: true, cost_approved: false, external_generation_confirmed: false,
        };
        let envelope = GenerateEnvelope { message_type: "generate", protocol_version: 1, request: &request, policy: &policy };
        let value = serde_json::to_value(envelope).unwrap();
        assert_eq!(value["message_type"], "generate");
        assert_eq!(value["protocol_version"], 1);
        assert_eq!(value["request"]["model_id"], "m");
    }
}
