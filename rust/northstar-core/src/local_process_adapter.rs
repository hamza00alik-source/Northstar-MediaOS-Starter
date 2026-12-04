//! Opt-in synchronous local inference adapter using a trusted executable.
//! It never invokes a shell, inherits no environment variables, and verifies
//! the returned artifact independently. A configured executable is trusted code.
use crate::generation::{ExecutionPolicy, GenerationReceipt, GenerationRequest, RuntimeKind};
use crate::generation_adapter::{
    validate_worker_response, verify_output_artifact, AdapterError, GenerationAdapter,
    RuntimeCapabilities, VerifiedArtifact, WorkerMessage, WorkerResponse,
};
use serde::{Deserialize, Serialize};
use std::{
    collections::BTreeMap,
    fs,
    io::{Read, Write},
    path::{Path, PathBuf},
    process::{Command, Stdio},
    sync::mpsc,
    thread,
    time::{Duration, Instant},
};
use thiserror::Error;

const PROTOCOL_VERSION: u16 = 1;
const MAX_RESPONSE_BYTES: usize = 64 * 1024;
const MAX_STDERR_BYTES: usize = 16 * 1024;

#[derive(Debug, Error)]
pub enum LocalProcessError {
    #[error("invalid worker configuration: {0}")]
    Configuration(String),
    #[error("worker launch failed: {0}")]
    Launch(String),
    #[error("worker stdin failed: {0}")]
    Stdin(String),
    #[error("worker exceeded its configured timeout")]
    Timeout,
    #[error("worker output reader failed")]
    Reader,
    #[error("worker response exceeded the configured protocol limit")]
    ResponseTooLarge,
    #[error("worker exited with status {status}: {stderr}")]
    Exit { status: String, stderr: String },
    #[error("worker returned invalid JSON: {0}")]
    ResponseJson(String),
    #[error("worker returned a non-completion response")]
    NotCompleted,
    #[error("worker receipt does not describe the requested model/runtime")]
    ReceiptMismatch,
    #[error(transparent)]
    Adapter(#[from] AdapterError),
}

/// This configuration is application-owned trusted configuration, never job payload.
#[derive(Debug, Clone)]
pub struct LocalProcessConfig {
    pub executable: PathBuf,
    pub args: Vec<String>,
    pub working_directory: PathBuf,
    pub artifact_root: PathBuf,
    pub environment: BTreeMap<String, String>,
    pub timeout: Duration,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct LocalGenerationResult {
    pub receipt: GenerationReceipt,
    pub artifact: VerifiedArtifact,
    pub worker_id: String,
}

pub struct LocalProcessAdapter {
    config: LocalProcessConfig,
    executable: PathBuf,
    working_directory: PathBuf,
    artifact_root: PathBuf,
    capabilities: RuntimeCapabilities,
}

impl LocalProcessAdapter {
    pub fn new(
        config: LocalProcessConfig,
        capabilities: RuntimeCapabilities,
    ) -> Result<Self, LocalProcessError> {
        if !config.executable.is_absolute() {
            return Err(LocalProcessError::Configuration(
                "executable must be an absolute path".into(),
            ));
        }
        if config.timeout.is_zero() || config.timeout > Duration::from_secs(86_400) {
            return Err(LocalProcessError::Configuration(
                "timeout must be between 1 millisecond and 24 hours".into(),
            ));
        }
        for key in config.environment.keys() {
            if key.is_empty()
                || !key.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
                || key.starts_with('=')
            {
                return Err(LocalProcessError::Configuration(
                    "environment contains an invalid variable name".into(),
                ));
            }
        }
        let executable = config.executable.canonicalize().map_err(|e| {
            LocalProcessError::Configuration(format!("cannot resolve executable: {e}"))
        })?;
        if !executable.is_file() {
            return Err(LocalProcessError::Configuration(
                "executable must resolve to a regular file".into(),
            ));
        }
        let working_directory = config.working_directory.canonicalize().map_err(|e| {
            LocalProcessError::Configuration(format!("cannot resolve working directory: {e}"))
        })?;
        if !working_directory.is_dir() {
            return Err(LocalProcessError::Configuration(
                "working directory must be a directory".into(),
            ));
        }
        fs::create_dir_all(&config.artifact_root).map_err(|e| {
            LocalProcessError::Configuration(format!("cannot create artifact root: {e}"))
        })?;
        let artifact_root = config.artifact_root.canonicalize().map_err(|e| {
            LocalProcessError::Configuration(format!("cannot resolve artifact root: {e}"))
        })?;
        if !artifact_root.is_dir() {
            return Err(LocalProcessError::Configuration(
                "artifact root must be a directory".into(),
            ));
        }
        Ok(Self {
            config,
            executable,
            working_directory,
            artifact_root,
            capabilities,
        })
    }

    pub fn generate(
        &self,
        request: &GenerationRequest,
        policy: &ExecutionPolicy,
    ) -> Result<LocalGenerationResult, LocalProcessError> {
        self.validate_request(request, policy)?;
        // Re-authorize immediately before launching the configured local worker.
        request.validate()?;
        policy.authorize()?;

        let message = WorkerMessage::Generate {
            protocol_version: PROTOCOL_VERSION,
            request: request.clone(),
            policy: policy.clone(),
        };
        let input = serde_json::to_vec(&message)
            .map_err(|e| LocalProcessError::Stdin(e.to_string()))?;

        let mut command = Command::new(&self.executable);
        command
            .args(&self.config.args)
            .current_dir(&self.working_directory)
            .env_clear()
            .envs(&self.config.environment)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());

        let mut child = command
            .spawn()
            .map_err(|e| LocalProcessError::Launch(e.to_string()))?;
        let mut stdin = child.stdin.take().ok_or_else(|| {
            LocalProcessError::Stdin("worker stdin was not available".into())
        })?;
        stdin
            .write_all(&input)
            .and_then(|_| stdin.write_all(b"\n"))
            .map_err(|e| {
                let _ = child.kill();
                LocalProcessError::Stdin(e.to_string())
            })?;
        drop(stdin);

        let stdout = child.stdout.take().ok_or(LocalProcessError::Reader)?;
        let stderr = child.stderr.take().ok_or(LocalProcessError::Reader)?;
        let stdout_thread = thread::spawn(move || read_bounded(stdout, MAX_RESPONSE_BYTES));
        let stderr_thread = thread::spawn(move || read_bounded(stderr, MAX_STDERR_BYTES));

        let started = Instant::now();
        let status = loop {
            match child.try_wait() {
                Ok(Some(status)) => break status,
                Ok(None) if started.elapsed() < self.config.timeout => {
                    thread::sleep(Duration::from_millis(20));
                }
                Ok(None) => {
                    let _ = child.kill();
                    let _ = child.wait();
                    let _ = stdout_thread.join();
                    let _ = stderr_thread.join();
                    return Err(LocalProcessError::Timeout);
                }
                Err(error) => {
                    let _ = child.kill();
                    let _ = child.wait();
                    let _ = stdout_thread.join();
                    let _ = stderr_thread.join();
                    return Err(LocalProcessError::Launch(error.to_string()));
                }
            }
        };

        let (stdout_bytes, stdout_overflow) =
            stdout_thread.join().map_err(|_| LocalProcessError::Reader)??;
        let (stderr_bytes, _) =
            stderr_thread.join().map_err(|_| LocalProcessError::Reader)??;
        let stderr_text = String::from_utf8_lossy(&stderr_bytes)
            .chars()
            .take(2000)
            .collect::<String>();

        if !status.success() {
            return Err(LocalProcessError::Exit {
                status: status.to_string(),
                stderr: stderr_text,
            });
        }
        if stdout_overflow {
            return Err(LocalProcessError::ResponseTooLarge);
        }

        let response: WorkerResponse = serde_json::from_slice(&stdout_bytes)
            .map_err(|e| LocalProcessError::ResponseJson(e.to_string()))?;
        validate_worker_response(&response, &request.request_id)?;
        let (receipt, output_path, worker_id) = match response {
            WorkerResponse::Completed {
                receipt,
                output_path,
                ..
            } => (receipt, output_path, "configured-local-worker".to_string()),
            _ => return Err(LocalProcessError::NotCompleted),
        };
        if receipt.runtime != RuntimeKind::Local
            || receipt.model_id != request.model_id
            || receipt.model_revision != request.model_revision
            || receipt.request_id != request.request_id
            || receipt.width != request.width
            || receipt.height != request.height
            || receipt.fps != request.fps
            || (receipt.duration_seconds - request.duration_seconds as f32).abs() > 1.0
        {
            return Err(LocalProcessError::ReceiptMismatch);
        }

        let supplied_path = PathBuf::from(output_path);
        let resolved_path = if supplied_path.is_absolute() {
            supplied_path
        } else {
            self.artifact_root.join(supplied_path)
        };
        let artifact =
            verify_output_artifact(&self.artifact_root, &resolved_path, &receipt)?;

        Ok(LocalGenerationResult {
            receipt,
            artifact,
            worker_id,
        })
    }

    pub fn artifact_root(&self) -> &Path {
        &self.artifact_root
    }
}

impl GenerationAdapter for LocalProcessAdapter {
    fn capabilities(&self) -> &RuntimeCapabilities {
        &self.capabilities
    }
    fn runtime_kind(&self) -> RuntimeKind {
        RuntimeKind::Local
    }
}

/// Drain the entire pipe to prevent a child from blocking, but retain only a
/// bounded prefix. The boolean reports whether the protocol limit was exceeded.
fn read_bounded<R: Read>(mut reader: R, limit: usize) -> std::io::Result<(Vec<u8>, bool)> {
    let mut kept = Vec::with_capacity(limit.min(8192));
    let mut overflow = false;
    let mut buffer = [0u8; 4096];
    loop {
        let count = reader.read(&mut buffer)?;
        if count == 0 {
            break;
        }
        let remaining = limit.saturating_sub(kept.len());
        let retain = remaining.min(count);
        kept.extend_from_slice(&buffer[..retain]);
        if retain < count {
            overflow = true;
        }
    }
    Ok((kept, overflow))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::generation::GenerationModality;

    fn capabilities() -> RuntimeCapabilities {
        RuntimeCapabilities {
            runtime_id: "test-local".into(),
            model_ids: vec!["test-model".into()],
            modalities: vec![GenerationModality::TextToVideo],
            max_duration_seconds: 4,
            max_width: 320,
            max_height: 320,
            max_fps: 12,
            supports_seed: true,
        }
    }

    #[cfg(unix)]
    #[test]
    fn refuses_relative_executable_path() {
        let dir = tempfile::tempdir().unwrap();
        let config = LocalProcessConfig {
            executable: "worker".into(),
            args: vec![],
            working_directory: dir.path().into(),
            artifact_root: dir.path().join("artifacts"),
            environment: BTreeMap::new(),
            timeout: Duration::from_secs(2),
        };
        assert!(matches!(
            LocalProcessAdapter::new(config, capabilities()),
            Err(LocalProcessError::Configuration(_))
        ));
    }

    #[test]
    fn bounded_reader_drains_but_caps_retained_bytes() {
        let input = b"abcdefgh";
        let (kept, overflow) = read_bounded(&input[..], 4).unwrap();
        assert_eq!(kept, b"abcd");
        assert!(overflow);
        let (kept, overflow) = read_bounded(&b"abc"[..], 4).unwrap();
        assert_eq!(kept, b"abc");
        assert!(!overflow);
    }
}
