//! Approval- and capability-gated preparation of queued shot jobs.
//! This module does not invoke inference or perform network/file side effects.
use crate::engine_registry::{
    DeviceProfile, EngineModality, EngineProfile, EngineRegistry, EngineRuntime,
    RouteConsent, RouteDecision, RouteRequest, RoutingError,
};
use crate::shot_pipeline::{ShotJobState, ShotPacket};
use crate::shot_store::{ShotStore, StoreError};
use thiserror::Error;

#[derive(Debug, Clone)]
pub struct ExecutionPlan {
    pub job_id: String,
    pub packet: ShotPacket,
    pub engine: EngineProfile,
    pub route: RouteDecision,
}

#[derive(Debug, Error)]
pub enum WorkerError {
    #[error(transparent)]
    Store(#[from] StoreError),
    #[error(transparent)]
    Routing(#[from] RoutingError),
    #[error("job must be queued before execution preparation")]
    NotQueued,
    #[error("queued job has no selected engine")]
    MissingEngine,
    #[error("selected engine is not the route-approved engine")]
    EngineMismatch,
    #[error("job approvals do not authorize this engine")]
    ApprovalMismatch,
    #[error("shot aspect ratio is invalid")]
    InvalidAspectRatio,
    #[error("asset bytes are missing or fail SHA-256 verification: {0}")]
    AssetDigestMismatch(String),
}

/// Builds a route request using a bounded 1280x720 working canvas.
/// The actual adapter must still enforce its own exact runtime capabilities.
fn dimensions(aspect: &str) -> Result<(u16, u16), WorkerError> {
    let (w, h) = aspect.split_once(':').ok_or(WorkerError::InvalidAspectRatio)?;
    let w: f64 = w.parse().map_err(|_| WorkerError::InvalidAspectRatio)?;
    let h: f64 = h.parse().map_err(|_| WorkerError::InvalidAspectRatio)?;
    if !w.is_finite() || !h.is_finite() || w <= 0.0 || h <= 0.0 {
        return Err(WorkerError::InvalidAspectRatio);
    }
    let scale = (1280.0 / w).min(720.0 / h);
    let width = (w * scale).round() as u16;
    let height = (h * scale).round() as u16;
    if width < 64 || height < 64 { return Err(WorkerError::InvalidAspectRatio); }
    Ok((width, height))
}

/// Loads a queued job and verifies that the registry independently selects the
/// same installed, license-cleared engine. No adapter is called here.
pub fn prepare_execution(
    store: &ShotStore,
    job_id: &str,
    registry: &EngineRegistry,
    device: DeviceProfile,
) -> Result<ExecutionPlan, WorkerError> {
    let (packet, job) = store.load(job_id)?;
    if job.state != ShotJobState::Queued { return Err(WorkerError::NotQueued); }
    let selected = job.engine_id.as_deref().ok_or(WorkerError::MissingEngine)?;
    let consent = RouteConsent {
        external_processing_approved_for_job: job.approvals.hosted_processing,
        cost_approved_for_job: job.approvals.cost,
    };
    let (width, height) = dimensions(&packet.aspect_ratio)?;
    let request = RouteRequest {
        modality: EngineModality::ImageToVideo,
        duration_seconds: packet.duration_seconds,
        width,
        height,
        needs_reference_images: !packet.characters.is_empty() || !packet.assets.is_empty(),
        deterministic_seed_required: false,
    };
    let route = registry.route(&request, device, consent)?;
    if route.selected_engine_id.as_deref() != Some(selected) {
        return Err(WorkerError::EngineMismatch);
    }
    let engine = registry.engines().iter().find(|e| e.id == selected)
        .cloned().ok_or(WorkerError::EngineMismatch)?;
    if !job.approvals.generation || !job.approvals.license
        || engine.external_processing && !job.approvals.hosted_processing
        || engine.cost_may_apply && !job.approvals.cost
        || (engine.runtime == EngineRuntime::Hosted) != job.hosted
    {
        return Err(WorkerError::ApprovalMismatch);
    }
    Ok(ExecutionPlan { job_id: job.job_id, packet, engine, route })
}

/// Verifies every packet asset against bytes supplied by the local asset store.
/// The caller must not pass provider-downloaded or untrusted bytes as authoritative.
pub fn verify_packet_assets(
    packet: &ShotPacket,
    local_asset_bytes: &std::collections::BTreeMap<String, Vec<u8>>,
) -> Result<(), WorkerError> {
    for asset in &packet.assets {
        let bytes = local_asset_bytes.get(&asset.asset_id)
            .ok_or_else(|| WorkerError::AssetDigestMismatch(asset.asset_id.clone()))?;
        if !crate::shot_store::verify_asset_digest(&asset.sha256, bytes) {
            return Err(WorkerError::AssetDigestMismatch(asset.asset_id.clone()));
        }
    }
    Ok(())
}
