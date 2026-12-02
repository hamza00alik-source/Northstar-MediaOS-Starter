//! Provider-independent generation contracts and fail-closed execution policy.
//! This module describes a generation request; it does not execute models or contact services.

use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum GenerationModality {
    TextToVideo,
    ImageToVideo,
    TextToImage,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RuntimeKind {
    Local,
    Hosted,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct GenerationRequest {
    pub schema_version: u16,
    pub request_id: String,
    pub model_id: String,
    pub model_revision: String,
    pub modality: GenerationModality,
    pub prompt: String,
    pub negative_prompt: Option<String>,
    pub duration_seconds: u16,
    pub width: u16,
    pub height: u16,
    pub fps: u16,
    pub seed: Option<u64>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ExecutionPolicy {
    pub runtime: RuntimeKind,
    pub model_enabled: bool,
    pub generation_allowed: bool,
    pub license_reviewed: bool,
    pub cost_approved: bool,
    pub external_generation_confirmed: bool,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct GenerationReceipt {
    pub schema_version: u16,
    pub request_id: String,
    pub model_id: String,
    pub model_revision: String,
    pub output_sha256: String,
    pub output_bytes: u64,
    pub duration_seconds: f32,
    pub width: u16,
    pub height: u16,
    pub fps: u16,
    pub runtime: RuntimeKind,
    /// Generation does not itself grant publication rights.
    pub publication_allowed: bool,
    /// Generation does not itself grant model-training rights.
    pub training_allowed: bool,
}

#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum GenerationError {
    #[error("schema version must be 1")]
    UnsupportedSchema,
    #[error("{0} must not be empty")]
    EmptyField(&'static str),
    #[error("{0} exceeds its maximum length")]
    FieldTooLong(&'static str),
    #[error("duration must be between 1 and 60 seconds")]
    InvalidDuration,
    #[error("dimensions must be between 64 and 4096 pixels")]
    InvalidDimensions,
    #[error("frame rate must be between 1 and 60")]
    InvalidFrameRate,
    #[error("model is disabled")]
    ModelDisabled,
    #[error("generation is not permitted by model policy")]
    GenerationNotAllowed,
    #[error("model license has not been reviewed")]
    LicenseNotReviewed,
    #[error("hosted generation requires explicit external-generation confirmation")]
    ExternalConfirmationRequired,
    #[error("hosted generation requires explicit cost approval")]
    CostApprovalRequired,
    #[error("output SHA-256 must be exactly 64 hexadecimal characters")]
    InvalidDigest,
    #[error("output file size must be greater than zero")]
    EmptyOutput,
}

impl GenerationRequest {
    pub fn validate(&self) -> Result<(), GenerationError> {
        if self.schema_version != 1 {
            return Err(GenerationError::UnsupportedSchema);
        }
        for (name, value, max) in [
            ("request_id", self.request_id.as_str(), 128usize),
            ("model_id", self.model_id.as_str(), 128usize),
            ("model_revision", self.model_revision.as_str(), 256usize),
            ("prompt", self.prompt.as_str(), 12_000usize),
        ] {
            if value.trim().is_empty() {
                return Err(GenerationError::EmptyField(name));
            }
            if value.len() > max {
                return Err(GenerationError::FieldTooLong(name));
            }
        }
        if let Some(negative) = &self.negative_prompt {
            if negative.len() > 12_000 {
                return Err(GenerationError::FieldTooLong("negative_prompt"));
            }
        }
        if !(1..=60).contains(&self.duration_seconds) {
            return Err(GenerationError::InvalidDuration);
        }
        if !(64..=4096).contains(&self.width) || !(64..=4096).contains(&self.height) {
            return Err(GenerationError::InvalidDimensions);
        }
        if !(1..=60).contains(&self.fps) {
            return Err(GenerationError::InvalidFrameRate);
        }
        Ok(())
    }
}

impl ExecutionPolicy {
    /// Checks authorization only. A successful decision does not execute inference.
    pub fn authorize(&self) -> Result<(), GenerationError> {
        if !self.model_enabled {
            return Err(GenerationError::ModelDisabled);
        }
        if !self.generation_allowed {
            return Err(GenerationError::GenerationNotAllowed);
        }
        if !self.license_reviewed {
            return Err(GenerationError::LicenseNotReviewed);
        }
        if self.runtime == RuntimeKind::Hosted {
            if !self.external_generation_confirmed {
                return Err(GenerationError::ExternalConfirmationRequired);
            }
            if !self.cost_approved {
                return Err(GenerationError::CostApprovalRequired);
            }
        }
        Ok(())
    }
}

impl GenerationReceipt {
    pub fn validate(&self) -> Result<(), GenerationError> {
        if self.schema_version != 1 {
            return Err(GenerationError::UnsupportedSchema);
        }
        if self.output_bytes == 0 {
            return Err(GenerationError::EmptyOutput);
        }
        if !self.duration_seconds.is_finite() || self.duration_seconds <= 0.0 {
            return Err(GenerationError::InvalidDuration);
        }
        let valid_digest = self.output_sha256.len() == 64
            && self.output_sha256.bytes().all(|b| b.is_ascii_hexdigit());
        if !valid_digest {
            return Err(GenerationError::InvalidDigest);
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn request() -> GenerationRequest {
        GenerationRequest {
            schema_version: 1,
            request_id: "run-1-shot-1".into(),
            model_id: "cogvideox-2b".into(),
            model_revision: "pinned-revision".into(),
            modality: GenerationModality::TextToVideo,
            prompt: "A cinematic macro shot of pink rock salt crystals".into(),
            negative_prompt: Some("text, logo, watermark".into()),
            duration_seconds: 6,
            width: 720,
            height: 480,
            fps: 8,
            seed: Some(42),
        }
    }

    fn local_policy() -> ExecutionPolicy {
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
    fn valid_request_passes() { assert!(request().validate().is_ok()); }

    #[test]
    fn blank_prompt_is_rejected() {
        let mut r = request();
        r.prompt = "  ".into();
        assert_eq!(r.validate(), Err(GenerationError::EmptyField("prompt")));
    }

    #[test]
    fn unsupported_schema_is_rejected() {
        let mut r = request();
        r.schema_version = 2;
        assert_eq!(r.validate(), Err(GenerationError::UnsupportedSchema));
    }

    #[test]
    fn excessive_duration_is_rejected() {
        let mut r = request();
        r.duration_seconds = 61;
        assert_eq!(r.validate(), Err(GenerationError::InvalidDuration));
    }

    #[test]
    fn invalid_dimensions_are_rejected() {
        let mut r = request();
        r.width = 32;
        assert_eq!(r.validate(), Err(GenerationError::InvalidDimensions));
    }

    #[test]
    fn invalid_fps_is_rejected() {
        let mut r = request();
        r.fps = 0;
        assert_eq!(r.validate(), Err(GenerationError::InvalidFrameRate));
    }

    #[test]
    fn disabled_model_is_rejected() {
        let mut p = local_policy();
        p.model_enabled = false;
        assert_eq!(p.authorize(), Err(GenerationError::ModelDisabled));
    }

    #[test]
    fn unreviewed_license_is_rejected() {
        let mut p = local_policy();
        p.license_reviewed = false;
        assert_eq!(p.authorize(), Err(GenerationError::LicenseNotReviewed));
    }

    #[test]
    fn local_generation_does_not_require_hosted_cost_approval() {
        assert!(local_policy().authorize().is_ok());
    }

    #[test]
    fn hosted_generation_requires_explicit_confirmation() {
        let mut p = local_policy();
        p.runtime = RuntimeKind::Hosted;
        p.cost_approved = true;
        assert_eq!(p.authorize(), Err(GenerationError::ExternalConfirmationRequired));
    }

    #[test]
    fn hosted_generation_requires_cost_approval() {
        let mut p = local_policy();
        p.runtime = RuntimeKind::Hosted;
        p.external_generation_confirmed = true;
        assert_eq!(p.authorize(), Err(GenerationError::CostApprovalRequired));
    }

    #[test]
    fn valid_hosted_policy_passes_only_when_both_gates_are_set() {
        let mut p = local_policy();
        p.runtime = RuntimeKind::Hosted;
        p.cost_approved = true;
        p.external_generation_confirmed = true;
        assert!(p.authorize().is_ok());
    }

    #[test]
    fn receipt_requires_sha256() {
        let receipt = GenerationReceipt {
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
        };
        assert_eq!(receipt.validate(), Err(GenerationError::InvalidDigest));
    }

    #[test]
    fn receipt_does_not_grant_publication_or_training_rights() {
        let receipt = GenerationReceipt {
            schema_version: 1,
            request_id: "r1".into(),
            model_id: "cogvideox-2b".into(),
            model_revision: "rev".into(),
            output_sha256: "a".repeat(64),
            output_bytes: 100,
            duration_seconds: 6.0,
            width: 720,
            height: 480,
            fps: 8,
            runtime: RuntimeKind::Local,
            publication_allowed: false,
            training_allowed: false,
        };
        assert!(receipt.validate().is_ok());
        assert!(!receipt.publication_allowed);
        assert!(!receipt.training_allowed);
    }
}
