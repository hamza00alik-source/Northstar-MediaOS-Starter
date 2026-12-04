//! Capability-aware engine catalogue and deterministic routing.
//! Catalogue entries are candidates, not proof of installation or availability.
//! No provider calls, downloads, payments, or external processing occur here.

use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all="snake_case")]
pub enum EngineRuntime { Local, Hosted, WorkflowHost }

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all="snake_case")]
pub enum EngineModality { TextToVideo, ImageToVideo, TextToImage, VideoToVideo }

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all="snake_case")]
pub enum Availability { CandidateOnly, Installed, Unavailable, Retired }

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all="snake_case")]
pub enum LicenseReview { Unknown, ReviewRequired, ReviewedForUse, Restricted }

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct EngineProfile {
    pub id: String,
    pub name: String,
    pub revision: String,
    pub runtime: EngineRuntime,
    pub modalities: Vec<EngineModality>,
    pub availability: Availability,
    pub license_review: LicenseReview,
    pub license_note: String,
    pub requires_gpu: bool,
    pub minimum_ram_mb: Option<u64>,
    pub minimum_vram_mb: Option<u64>,
    pub max_clip_seconds: Option<u16>,
    pub max_width: Option<u16>,
    pub max_height: Option<u16>,
    pub supports_reference_images: bool,
    pub supports_seed: bool,
    pub external_processing: bool,
    pub cost_may_apply: bool,
}

impl EngineProfile {
    pub fn validate(&self) -> Result<(), RoutingError> {
        for (field, value) in [("id", &self.id), ("name", &self.name), ("revision", &self.revision), ("license_note", &self.license_note)] {
            if value.trim().is_empty() { return Err(RoutingError::InvalidProfile(field)); }
        }
        if self.modalities.is_empty() { return Err(RoutingError::InvalidProfile("modalities")); }
        if self.external_processing != (self.runtime == EngineRuntime::Hosted) {
            return Err(RoutingError::InvalidProfile("external_processing/runtime mismatch"));
        }
        if self.minimum_vram_mb.is_some() && !self.requires_gpu {
            return Err(RoutingError::InvalidProfile("VRAM requirement without GPU requirement"));
        }
        Ok(())
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct DeviceProfile {
    pub ram_mb: Option<u64>,
    pub vram_mb: Option<u64>,
    pub has_gpu: bool,
    pub offline_only: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RouteRequest {
    pub modality: EngineModality,
    pub duration_seconds: u16,
    pub width: u16,
    pub height: u16,
    pub needs_reference_images: bool,
    pub deterministic_seed_required: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct RouteConsent {
    /// Must be explicitly true for this job before hosted processing can be selected.
    pub external_processing_approved_for_job: bool,
    /// Must be explicitly true when the provider may charge or incur usage costs.
    pub cost_approved_for_job: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RouteDecision {
    pub selected_engine_id: Option<String>,
    pub eligible_engine_ids: Vec<String>,
    pub rejected: Vec<RejectedEngine>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RejectedEngine {
    pub engine_id: String,
    pub reasons: Vec<String>,
}

#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum RoutingError {
    #[error("invalid engine profile: {0}")]
    InvalidProfile(&'static str),
    #[error("duplicate engine id: {0}")]
    DuplicateEngine(String),
    #[error("invalid route request")]
    InvalidRequest,
}

pub struct EngineRegistry { engines: Vec<EngineProfile> }

impl EngineRegistry {
    pub fn new(engines: Vec<EngineProfile>) -> Result<Self, RoutingError> {
        let mut ids = std::collections::BTreeSet::new();
        for engine in &engines {
            engine.validate()?;
            if !ids.insert(engine.id.as_str()) { return Err(RoutingError::DuplicateEngine(engine.id.clone())); }
        }
        Ok(Self { engines })
    }

    pub fn engines(&self) -> &[EngineProfile] { &self.engines }

    /// Deterministic, fail-closed selection. Local engines are preferred.
    /// Candidate-only catalogue entries are never treated as installed.
    pub fn route(&self, request: &RouteRequest, device: DeviceProfile, consent: RouteConsent) -> Result<RouteDecision, RoutingError> {
        if request.duration_seconds == 0 || request.width < 64 || request.height < 64 || request.width > 4096 || request.height > 4096 {
            return Err(RoutingError::InvalidRequest);
        }
        let mut eligible: Vec<&EngineProfile> = Vec::new();
        let mut rejected = Vec::new();
        for e in &self.engines {
            let mut reasons = Vec::new();
            if e.availability != Availability::Installed { reasons.push("engine is not installed and verified".into()); }
            if e.license_review != LicenseReview::ReviewedForUse { reasons.push("license is not cleared for this use".into()); }
            if !e.modalities.contains(&request.modality) { reasons.push("requested modality is unsupported".into()); }
            if e.max_clip_seconds.is_some_and(|v| request.duration_seconds > v) { reasons.push("requested clip exceeds engine duration limit".into()); }
            if e.max_width.is_some_and(|v| request.width > v) || e.max_height.is_some_and(|v| request.height > v) { reasons.push("requested resolution exceeds engine limit".into()); }
            if request.needs_reference_images && !e.supports_reference_images { reasons.push("reference images are unsupported".into()); }
            if request.deterministic_seed_required && !e.supports_seed { reasons.push("deterministic seed is unsupported".into()); }
            if e.requires_gpu && !device.has_gpu { reasons.push("device has no compatible GPU".into()); }
            if let Some(min) = e.minimum_ram_mb {
                if device.ram_mb.is_none_or(|ram| ram < min) { reasons.push("device RAM is unknown or below minimum".into()); }
            }
            if let Some(min) = e.minimum_vram_mb {
                if device.vram_mb.is_none_or(|vram| vram < min) { reasons.push("device VRAM is unknown or below minimum".into()); }
            }
            if device.offline_only && e.runtime != EngineRuntime::Local { reasons.push("offline-only mode blocks external processing".into()); }
            if e.external_processing && !consent.external_processing_approved_for_job { reasons.push("job-specific external processing approval is missing".into()); }
            if e.cost_may_apply && !consent.cost_approved_for_job { reasons.push("job-specific cost approval is missing".into()); }
            if reasons.is_empty() { eligible.push(e); } else { rejected.push(RejectedEngine { engine_id:e.id.clone(), reasons }); }
        }
        eligible.sort_by_key(|e| match e.runtime { EngineRuntime::Local => 0, EngineRuntime::WorkflowHost => 1, EngineRuntime::Hosted => 2 });
        let eligible_engine_ids = eligible.iter().map(|e| e.id.clone()).collect::<Vec<_>>();
        let selected_engine_id = eligible.first().map(|e| e.id.clone());
        Ok(RouteDecision { selected_engine_id, eligible_engine_ids, rejected })
    }
}

/// Seed catalogue only. Candidate entries intentionally cannot be routed until
/// an operator verifies installation, exact model revision, terms and capabilities.
pub fn candidate_catalogue() -> Vec<EngineProfile> {
    vec![
        EngineProfile { id:"agnes-video-2.5-flash-candidate".into(), name:"Agnes Video 2.5 Flash (free hosted candidate)".into(), revision:"agnes-video-2.5-flash; provider-managed revision".into(), runtime:EngineRuntime::Hosted, modalities:vec![EngineModality::TextToVideo,EngineModality::ImageToVideo], availability:Availability::CandidateOnly, license_review:LicenseReview::ReviewRequired, license_note:"Text and reference-image-to-video adapter v1; free Flash endpoint currently documented at 4–12 seconds and 720P. Requires a user API key and sends prompts to Agnes. Reference/keyframe mode is not yet integrated. Review provider terms, privacy and commercial-use rights before enabling. Shared queue may be busy.".into(), requires_gpu:false, minimum_ram_mb:None, minimum_vram_mb:None, max_clip_seconds:Some(12), max_width:Some(1920), max_height:Some(1280), supports_reference_images:true, supports_seed:true, external_processing:true, cost_may_apply:true },
        EngineProfile { id:"wan22-local-candidate".into(), name:"Wan 2.2 (local candidate)".into(), revision:"exact checkpoint and variant must be pinned".into(), runtime:EngineRuntime::Local, modalities:vec![EngineModality::TextToVideo,EngineModality::ImageToVideo], availability:Availability::CandidateOnly, license_review:LicenseReview::ReviewRequired, license_note:"Review the exact checkpoint license and hardware requirements".into(), requires_gpu:true, minimum_ram_mb:Some(16_384), minimum_vram_mb:Some(12_288), max_clip_seconds:None, max_width:Some(1280), max_height:Some(720), supports_reference_images:true, supports_seed:true, external_processing:false, cost_may_apply:false },
        EngineProfile { id:"comfyui-workflow-candidate".into(), name:"ComfyUI workflow runtime".into(), revision:"workflow and node versions must be pinned".into(), runtime:EngineRuntime::WorkflowHost, modalities:vec![EngineModality::TextToVideo,EngineModality::ImageToVideo,EngineModality::TextToImage], availability:Availability::CandidateOnly, license_review:LicenseReview::ReviewRequired, license_note:"Review every loaded checkpoint, custom node and workflow license".into(), requires_gpu:true, minimum_ram_mb:Some(8_192), minimum_vram_mb:Some(8_192), max_clip_seconds:None, max_width:None, max_height:None, supports_reference_images:true, supports_seed:true, external_processing:false, cost_may_apply:false },
    ]
}

#[cfg(test)]
mod tests {
    use super::*;
    fn installed_local() -> EngineProfile {
        EngineProfile { id:"local-test".into(), name:"Local test".into(), revision:"1".into(), runtime:EngineRuntime::Local, modalities:vec![EngineModality::TextToVideo], availability:Availability::Installed, license_review:LicenseReview::ReviewedForUse, license_note:"Test fixture".into(), requires_gpu:false, minimum_ram_mb:Some(1024), minimum_vram_mb:None, max_clip_seconds:Some(10), max_width:Some(1280), max_height:Some(720), supports_reference_images:true, supports_seed:true, external_processing:false, cost_may_apply:false }
    }
    fn req() -> RouteRequest { RouteRequest { modality:EngineModality::TextToVideo, duration_seconds:8, width:720, height:480, needs_reference_images:true, deterministic_seed_required:true } }
    fn device() -> DeviceProfile { DeviceProfile { ram_mb:Some(4096), vram_mb:None, has_gpu:false, offline_only:true } }
    fn consent() -> RouteConsent { RouteConsent { external_processing_approved_for_job:false, cost_approved_for_job:false } }

    #[test] fn installed_local_engine_is_selected() {
        let r=EngineRegistry::new(vec![installed_local()]).unwrap().route(&req(),device(),consent()).unwrap();
        assert_eq!(r.selected_engine_id.as_deref(),Some("local-test"));
    }
    #[test] fn local_route_needs_no_hosted_consent() { assert!(EngineRegistry::new(vec![installed_local()]).unwrap().route(&req(),device(),consent()).unwrap().selected_engine_id.is_some()); }
    #[test] fn candidate_catalogue_is_never_selected() {
        let r=EngineRegistry::new(candidate_catalogue()).unwrap().route(&req(),device(),consent()).unwrap();
        assert!(r.selected_engine_id.is_none());
        assert!(r.rejected.iter().all(|x|x.reasons.iter().any(|s|s.contains("not installed"))));
    }
    #[test] fn hosted_engine_requires_job_specific_consent_and_cost_approval() {
        let mut e=installed_local(); e.id="hosted".into(); e.runtime=EngineRuntime::Hosted; e.external_processing=true; e.cost_may_apply=true;
        let registry=EngineRegistry::new(vec![e]).unwrap();
        assert!(registry.route(&req(),DeviceProfile{offline_only:false,..device()},consent()).unwrap().selected_engine_id.is_none());
        let ok=RouteConsent{external_processing_approved_for_job:true,cost_approved_for_job:true};
        assert_eq!(registry.route(&req(),DeviceProfile{offline_only:false,..device()},ok).unwrap().selected_engine_id.as_deref(),Some("hosted"));
    }
    #[test] fn insufficient_hardware_rejects_engine() {
        let mut e=installed_local();e.requires_gpu=true;e.minimum_vram_mb=Some(8000);
        let r=EngineRegistry::new(vec![e]).unwrap().route(&req(),device(),consent()).unwrap();
        assert!(r.selected_engine_id.is_none());
        assert!(r.rejected[0].reasons.iter().any(|s|s.contains("GPU")));
    }
    #[test] fn unsupported_reference_images_reject_engine() {
        let mut e=installed_local();e.supports_reference_images=false;
        let r=EngineRegistry::new(vec![e]).unwrap().route(&req(),device(),consent()).unwrap();
        assert!(r.selected_engine_id.is_none());
    }
    #[test] fn duplicate_ids_are_rejected() {
        assert!(matches!(EngineRegistry::new(vec![installed_local(),installed_local()]),Err(RoutingError::DuplicateEngine(_))));
    }
    #[test] fn inconsistent_hosted_flag_is_rejected() {
        let mut e=installed_local();e.runtime=EngineRuntime::Hosted;
        assert_eq!(e.validate(),Err(RoutingError::InvalidProfile("external_processing/runtime mismatch")));
    }
}
