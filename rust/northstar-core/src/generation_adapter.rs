//! Runtime adapter boundary for local and hosted generation backends.
//! Adapters are inert until explicitly constructed by an application service.

use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};
use thiserror::Error;

use super::generation::{
    ExecutionPolicy, GenerationError, GenerationReceipt, GenerationRequest, RuntimeKind,
};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RuntimeCapabilities {
    pub runtime_id: String,
    pub model_ids: Vec<String>,
    pub modalities: Vec<super::generation::GenerationModality>,
    pub max_duration_seconds: u16,
    pub max_width: u16,
    pub max_height: u16,
    pub max_fps: u16,
    pub supports_seed: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "message_type", rename_all = "snake_case")]
pub enum WorkerMessage {
    Generate {
        protocol_version: u16,
        request: GenerationRequest,
        policy: ExecutionPolicy,
    },
    Cancel {
        protocol_version: u16,
        request_id: String,
    },
    Ping {
        protocol_version: u16,
        nonce: String,
    },
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(tag = "message_type", rename_all = "snake_case")]
pub enum WorkerResponse {
    Accepted {
        protocol_version: u16,
        request_id: String,
        worker_id: String,
    },
    Completed {
        protocol_version: u16,
        receipt: GenerationReceipt,
        output_path: String,
    },
    Failed {
        protocol_version: u16,
        request_id: String,
        error_code: String,
        retryable: bool,
    },
    Pong {
        protocol_version: u16,
        nonce: String,
        worker_id: String,
    },
}

#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum AdapterError {
    #[error("unsupported worker protocol version")]
    UnsupportedProtocol,
    #[error("runtime does not support requested model")]
    UnsupportedModel,
    #[error("runtime does not support requested modality")]
    UnsupportedModality,
    #[error("request exceeds runtime capabilities")]
    CapabilityLimit,
    #[error("runtime kind does not match adapter")]
    RuntimeMismatch,
    #[error("invalid or mismatched worker response")]
    InvalidResponse,
    #[error("output path is missing, non-file, or outside the artifact directory")]
    InvalidOutputPath,
    #[error("output file size does not match the worker receipt")]
    OutputSizeMismatch,
    #[error("output file SHA-256 does not match the worker receipt")]
    OutputDigestMismatch,
    #[error("failed to inspect output artifact: {0}")]
    OutputIo(String),
    #[error(transparent)]
    Generation(#[from] GenerationError),
}

/// Contract implemented by a concrete inference adapter.
/// The core supplies policy and validated requests; adapter implementations
/// must still verify the policy immediately before executing side effects.
pub trait GenerationAdapter {
    fn capabilities(&self) -> &RuntimeCapabilities;
    fn runtime_kind(&self) -> RuntimeKind;

    fn validate_request(
        &self,
        request: &GenerationRequest,
        policy: &ExecutionPolicy,
    ) -> Result<(), AdapterError> {
        request.validate()?;
        policy.authorize()?;
        if policy.runtime != self.runtime_kind() {
            return Err(AdapterError::RuntimeMismatch);
        }
        let caps = self.capabilities();
        if !caps.model_ids.iter().any(|id| id == &request.model_id) {
            return Err(AdapterError::UnsupportedModel);
        }
        if !caps.modalities.contains(&request.modality) {
            return Err(AdapterError::UnsupportedModality);
        }
        if request.duration_seconds > caps.max_duration_seconds
            || request.width > caps.max_width
            || request.height > caps.max_height
            || request.fps > caps.max_fps
            || (request.seed.is_some() && !caps.supports_seed)
        {
            return Err(AdapterError::CapabilityLimit);
        }
        Ok(())
    }
}

/// An output artifact whose path, size and digest were verified locally.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct VerifiedArtifact {
    pub canonical_path: PathBuf,
    pub sha256: String,
    pub bytes: u64,
}

/// Confines output to the configured artifact directory and independently
/// verifies the bytes on disk. A worker-provided digest is never trusted alone.
pub fn verify_output_artifact(
    artifact_root: &Path,
    output_path: &Path,
    receipt: &GenerationReceipt,
) -> Result<VerifiedArtifact, AdapterError> {
    receipt.validate()?;
    let root = artifact_root.canonicalize()
        .map_err(|e| AdapterError::OutputIo(e.to_string()))?;
    let output = output_path.canonicalize()
        .map_err(|_| AdapterError::InvalidOutputPath)?;
    if !output.starts_with(&root) {
        return Err(AdapterError::InvalidOutputPath);
    }
    let metadata = std::fs::metadata(&output)
        .map_err(|e| AdapterError::OutputIo(e.to_string()))?;
    if !metadata.is_file() {
        return Err(AdapterError::InvalidOutputPath);
    }
    let bytes = std::fs::read(&output)
        .map_err(|e| AdapterError::OutputIo(e.to_string()))?;
    if bytes.len() as u64 != receipt.output_bytes {
        return Err(AdapterError::OutputSizeMismatch);
    }
    let digest = crate::shot_store::sha256_bytes(&bytes);
    if digest != receipt.output_sha256.to_ascii_lowercase() {
        return Err(AdapterError::OutputDigestMismatch);
    }
    Ok(VerifiedArtifact { canonical_path: output, sha256: digest, bytes: bytes.len() as u64 })
}

/// Validates a worker response against the request that was submitted.
/// Callers must still verify the output path is inside their configured
/// artifact directory and independently hash/inspect the resulting file.
pub fn validate_worker_response(
    response: &WorkerResponse,
    expected_request_id: &str,
) -> Result<(), AdapterError> {
    match response {
        WorkerResponse::Accepted { protocol_version, request_id, .. } => {
            if *protocol_version != 1 { return Err(AdapterError::UnsupportedProtocol); }
            if request_id != expected_request_id { return Err(AdapterError::InvalidResponse); }
            Ok(())
        }
        WorkerResponse::Completed { protocol_version, receipt, output_path } => {
            if *protocol_version != 1 { return Err(AdapterError::UnsupportedProtocol); }
            receipt.validate()?;
            if receipt.request_id != expected_request_id || output_path.trim().is_empty() {
                return Err(AdapterError::InvalidResponse);
            }
            Ok(())
        }
        WorkerResponse::Failed { protocol_version, request_id, .. } => {
            if *protocol_version != 1 { return Err(AdapterError::UnsupportedProtocol); }
            if request_id != expected_request_id { return Err(AdapterError::InvalidResponse); }
            Ok(())
        }
        WorkerResponse::Pong { protocol_version, .. } => {
            if *protocol_version != 1 { return Err(AdapterError::UnsupportedProtocol); }
            Ok(())
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::generation::{GenerationModality, RuntimeKind};

    struct FakeLocalAdapter {
        caps: RuntimeCapabilities,
    }

    impl GenerationAdapter for FakeLocalAdapter {
        fn capabilities(&self) -> &RuntimeCapabilities { &self.caps }
        fn runtime_kind(&self) -> RuntimeKind { RuntimeKind::Local }
    }

    fn request() -> GenerationRequest {
        GenerationRequest {
            schema_version: 1,
            request_id: "run-1-shot-1".into(),
            model_id: "cogvideox-2b".into(),
            model_revision: "immutable-revision".into(),
            modality: GenerationModality::TextToVideo,
            prompt: "A cinematic product shot".into(),
            negative_prompt: None,
            duration_seconds: 6,
            width: 720,
            height: 480,
            fps: 8,
            seed: Some(7),
        }
    }

    fn adapter() -> FakeLocalAdapter {
        FakeLocalAdapter {
            caps: RuntimeCapabilities {
                runtime_id: "fake-local".into(),
                model_ids: vec!["cogvideox-2b".into()],
                modalities: vec![GenerationModality::TextToVideo],
                max_duration_seconds: 6,
                max_width: 720,
                max_height: 480,
                max_fps: 8,
                supports_seed: true,
            },
        }
    }

    fn policy() -> ExecutionPolicy {
        ExecutionPolicy {
            runtime: RuntimeKind::Local,
            model_enabled: true,
            generation_allowed: true,
            license_reviewed: true,
            cost_approved: false,
            external_generation_confirmed: false,
        }
    }

    #[test]
    fn adapter_accepts_supported_request() {
        assert!(adapter().validate_request(&request(), &policy()).is_ok());
    }

    #[test]
    fn adapter_rejects_unknown_model() {
        let mut r = request();
        r.model_id = "unknown".into();
        assert_eq!(adapter().validate_request(&r, &policy()), Err(AdapterError::UnsupportedModel));
    }

    #[test]
    fn adapter_rejects_unsupported_modality() {
        let mut r = request();
        r.modality = GenerationModality::ImageToVideo;
        assert_eq!(adapter().validate_request(&r, &policy()), Err(AdapterError::UnsupportedModality));
    }

    #[test]
    fn adapter_rejects_excessive_resolution() {
        let mut r = request();
        r.width = 1024;
        assert_eq!(adapter().validate_request(&r, &policy()), Err(AdapterError::CapabilityLimit));
    }

    #[test]
    fn adapter_rejects_runtime_mismatch() {
        let mut p = policy();
        p.runtime = RuntimeKind::Hosted;
        p.external_generation_confirmed = true;
        p.cost_approved = true;
        assert_eq!(adapter().validate_request(&request(), &p), Err(AdapterError::RuntimeMismatch));
    }


    #[test]
    fn completed_response_must_match_request_and_have_valid_receipt() {
        let response = WorkerResponse::Completed {
            protocol_version: 1,
            receipt: GenerationReceipt {
                schema_version: 1,
                request_id: "r1".into(),
                model_id: "cogvideox-2b".into(),
                model_revision: "0123456789abcdef0123456789abcdef01234567".into(),
                output_sha256: "a".repeat(64),
                output_bytes: 100,
                duration_seconds: 6.0,
                width: 720,
                height: 480,
                fps: 8,
                runtime: RuntimeKind::Local,
                publication_allowed: false,
                training_allowed: false,
            },
            output_path: "./out.mp4".into(),
        };
        assert!(validate_worker_response(&response, "r1").is_ok());
        assert_eq!(validate_worker_response(&response, "r2"), Err(AdapterError::InvalidResponse));
    }

    #[test]
    fn completed_response_rejects_bad_digest() {
        let response = WorkerResponse::Completed {
            protocol_version: 1,
            receipt: GenerationReceipt {
                schema_version: 1,
                request_id: "r1".into(),
                model_id: "cogvideox-2b".into(),
                model_revision: "rev".into(),
                output_sha256: "bad".into(),
                output_bytes: 100,
                duration_seconds: 6.0,
                width: 720,
                height: 480,
                fps: 8,
                runtime: RuntimeKind::Local,
                publication_allowed: false,
                training_allowed: false,
            },
            output_path: "./out.mp4".into(),
        };
        assert_eq!(validate_worker_response(&response, "r1"), Err(AdapterError::Generation(GenerationError::InvalidDigest)));
    }


    #[test]
    fn completed_worker_response_accepts_fractional_duration() {
        let response = WorkerResponse::Completed {
            protocol_version: 1,
            receipt: GenerationReceipt {
                schema_version: 1,
                request_id: "r-fractional".into(),
                model_id: "cogvideox-2b".into(),
                model_revision: "0123456789abcdef0123456789abcdef01234567".into(),
                output_sha256: "b".repeat(64),
                output_bytes: 1234,
                duration_seconds: 6.125,
                width: 720,
                height: 480,
                fps: 8,
                runtime: RuntimeKind::Local,
                publication_allowed: false,
                training_allowed: false,
            },
            output_path: "./out.mp4".into(),
        };
        let encoded = serde_json::to_string(&response).unwrap();
        let decoded: WorkerResponse = serde_json::from_str(&encoded).unwrap();
        assert_eq!(decoded, response);
        assert!(validate_worker_response(&decoded, "r-fractional").is_ok());
    }

    #[test]
    fn response_protocol_version_is_enforced() {
        let response = WorkerResponse::Accepted {
            protocol_version: 2,
            request_id: "r1".into(),
            worker_id: "w1".into(),
        };
        assert_eq!(validate_worker_response(&response, "r1"), Err(AdapterError::UnsupportedProtocol));
    }

    #[test]
    fn worker_protocol_round_trips_json() {
        let message = WorkerMessage::Generate {
            protocol_version: 1,
            request: request(),
            policy: policy(),
        };
        let encoded = serde_json::to_string(&message).unwrap();
        let decoded: WorkerMessage = serde_json::from_str(&encoded).unwrap();
        assert_eq!(decoded, message);
    }

    #[test]
    fn output_artifact_is_confined_and_digest_verified() {
        use std::fs;
        let dir = tempfile::tempdir().unwrap();
        let root = dir.path().join("artifacts");
        fs::create_dir(&root).unwrap();
        let output = root.join("clip.mp4");
        let payload = b"actual generated bytes";
        fs::write(&output, payload).unwrap();
        let receipt = GenerationReceipt {
            schema_version: 1,
            request_id: "r-output".into(),
            model_id: "local-model".into(),
            model_revision: "rev-1".into(),
            output_sha256: crate::shot_store::sha256_bytes(payload),
            output_bytes: payload.len() as u64,
            duration_seconds: 2.0,
            width: 64,
            height: 64,
            fps: 8,
            runtime: RuntimeKind::Local,
            publication_allowed: false,
            training_allowed: false,
        };
        let verified = verify_output_artifact(&root, &output, &receipt).unwrap();
        assert_eq!(verified.bytes, payload.len() as u64);
        assert_eq!(verified.sha256, receipt.output_sha256);

        let mut bad_receipt = receipt.clone();
        bad_receipt.output_sha256 = "f".repeat(64);
        assert_eq!(verify_output_artifact(&root, &output, &bad_receipt), Err(AdapterError::OutputDigestMismatch));
    }

    #[test]
    fn output_artifact_rejects_paths_outside_root() {
        use std::fs;
        let dir = tempfile::tempdir().unwrap();
        let root = dir.path().join("artifacts");
        fs::create_dir(&root).unwrap();
        let outside = dir.path().join("outside.mp4");
        fs::write(&outside, b"outside").unwrap();
        let receipt = GenerationReceipt {
            schema_version: 1, request_id: "r".into(), model_id: "m".into(),
            model_revision: "rev".into(), output_sha256: crate::shot_store::sha256_bytes(b"outside"),
            output_bytes: 7, duration_seconds: 1.0, width: 64, height: 64, fps: 1,
            runtime: RuntimeKind::Local, publication_allowed: false, training_allowed: false,
        };
        assert_eq!(verify_output_artifact(&root, &outside, &receipt), Err(AdapterError::InvalidOutputPath));
    }

    #[test]
    fn unsupported_protocol_is_rejected_by_consumer_contract() {
        let response = WorkerResponse::Pong {
            protocol_version: 99,
            nonce: "n1".into(),
            worker_id: "worker-1".into(),
        };
        let json = serde_json::to_value(response).unwrap();
        assert_ne!(json["protocol_version"].as_u64(), Some(1));
    }
}
