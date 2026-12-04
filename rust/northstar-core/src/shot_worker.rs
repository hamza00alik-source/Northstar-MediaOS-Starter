//! Approval- and capability-gated shot preparation and explicit hosted execution.
//! Preparation helpers are side-effect free; the explicit Agnes execution entry point below may perform hosted inference.
use crate::engine_registry::{
    DeviceProfile, EngineModality, EngineProfile, EngineRegistry, EngineRuntime,
    RouteConsent, RouteDecision, RouteRequest, RoutingError,
};
use crate::shot_pipeline::{JobApprovals, ShotJobState, ShotPacket};
use crate::generation::{GenerationError, GenerationModality, GenerationRequest};
use crate::shot_store::{ShotStore, StoreError};
use thiserror::Error;

#[derive(Debug, Clone)]
pub struct ExecutionPlan {
    pub job_id: String,
    pub packet: ShotPacket,
    pub engine: EngineProfile,
    pub route: RouteDecision,
    pub approvals: JobApprovals,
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
    #[error("Agnes reference mode accepts at most five reference images")]
    TooManyHostedReferences,
    #[error("a required reference asset has no public HTTPS URL: {0}")]
    MissingPublicReference(String),
    #[error("reference URL is not a safe public HTTPS image URL: {0}")]
    UnsafePublicReference(String),
}


/// Convert a verified shot plan into a text-only model request. Character bibles,
/// costumes, locations and continuity notes are repeated in the prompt so text-only
/// engines receive the same canon for each shot. This does not attach reference images.
pub fn build_text_generation_request(
    plan: &ExecutionPlan,
    model_id: &str,
    model_revision: &str,
    width: u16,
    height: u16,
    fps: u16,
    seed: Option<u64>,
) -> Result<GenerationRequest, GenerationError> {
    build_generation_request_for_modality(
        plan, model_id, model_revision, width, height, fps, seed,
        GenerationModality::TextToVideo,
    )
}

/// Build the same canonical shot prompt for an image/reference-conditioned video engine.
/// Reference media URLs are supplied separately to the selected adapter.
pub fn build_reference_generation_request(
    plan: &ExecutionPlan,
    model_id: &str,
    model_revision: &str,
    width: u16,
    height: u16,
    fps: u16,
    seed: Option<u64>,
) -> Result<GenerationRequest, GenerationError> {
    build_generation_request_for_modality(
        plan, model_id, model_revision, width, height, fps, seed,
        GenerationModality::ImageToVideo,
    )
}

fn build_generation_request_for_modality(
    plan: &ExecutionPlan,
    model_id: &str,
    model_revision: &str,
    width: u16,
    height: u16,
    fps: u16,
    seed: Option<u64>,
    modality: GenerationModality,
) -> Result<GenerationRequest, GenerationError> {
    let packet = &plan.packet;
    let mut prompt = format!(
        "NORTHSTAR CONTINUITY BRIEF\nProject: {}\nScene: {} ({})\nShot: {} / order {}\nLocation: {}\nLocation visual description: {}\n\nSHOT ACTION:\n{}",
        packet.project_title, packet.scene_title, packet.scene_id, packet.shot_id,
        packet.shot_order, packet.location_id, packet.location_description, packet.prompt
    );
    if let Some(previous) = &packet.predecessor_shot_id {
        prompt.push_str(&format!("\n\nPREDECESSOR: Continue the established visual story after shot {previous}. Preserve screen direction, lighting, time of day and spatial geography."));
    }
    for character in &packet.characters {
        prompt.push_str(&format!(
            "\n\nCHARACTER CANON — {} ({})\nImmutable identity: {}\nAge description: {}\nCostume: {} — {}",
            character.canonical_name, character.character_id, character.immutable_identity,
            character.age_description, character.costume_id, character.costume_description
        ));
        for (trait_name, trait_value) in &character.physical_traits {
            prompt.push_str(&format!("\n{trait_name}: {trait_value}"));
        }
        if !character.personality_traits.is_empty() {
            prompt.push_str(&format!("\nPersonality: {}", character.personality_traits.join(", ")));
        }
    }
    if !packet.continuity_rules.is_empty() {
        prompt.push_str("\n\nPROJECT CONTINUITY RULES:");
        for rule in &packet.continuity_rules { prompt.push_str(&format!("\n- {rule}")); }
    }
    if !packet.continuity_notes.is_empty() {
        prompt.push_str("\n\nSHOT CONTINUITY NOTES:");
        for note in &packet.continuity_notes { prompt.push_str(&format!("\n- {note}")); }
    }
    let request = GenerationRequest {
        schema_version: 1,
        request_id: plan.job_id.clone(),
        model_id: model_id.to_owned(),
        model_revision: model_revision.to_owned(),
        modality,
        prompt,
        negative_prompt: packet.negative_prompt.clone(),
        duration_seconds: packet.duration_seconds,
        width,
        height,
        fps,
        seed,
    };
    request.validate()?;
    Ok(request)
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
    let needs_reference_images = !packet.assets.is_empty();
    let modality = if needs_reference_images {
        EngineModality::ImageToVideo
    } else {
        EngineModality::TextToVideo
    };
    let request = RouteRequest {
        modality,
        duration_seconds: packet.duration_seconds,
        width,
        height,
        needs_reference_images,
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
    Ok(ExecutionPlan { job_id: job.job_id, packet, engine, route, approvals: job.approvals })
}

/// Safe entry point for callers preparing real adapter execution. It verifies all
/// packet assets against bytes from the local asset store before returning a plan.
/// Adapter code should accept plans produced through this function, not the
/// lower-level preparation helper.
pub fn prepare_execution_with_verified_assets(
    store: &ShotStore,
    job_id: &str,
    registry: &EngineRegistry,
    device: DeviceProfile,
    local_asset_bytes: &std::collections::BTreeMap<String, Vec<u8>>,
) -> Result<ExecutionPlan, WorkerError> {
    let plan = prepare_execution(store, job_id, registry, device)?;
    verify_packet_assets(&plan.packet, local_asset_bytes)?;
    Ok(plan)
}

/// Resolve every packet asset to a public HTTPS URL for the hosted provider.
/// Local asset bytes must be independently verified before this mapping is used.
pub fn public_reference_urls(
    plan: &ExecutionPlan,
    public_urls_by_asset_id: &std::collections::BTreeMap<String, String>,
) -> Result<Vec<String>, WorkerError> {
    if plan.packet.assets.len() > 5 { return Err(WorkerError::TooManyHostedReferences); }
    let mut urls = Vec::with_capacity(plan.packet.assets.len());
    for asset in &plan.packet.assets {
        let value = public_urls_by_asset_id.get(&asset.asset_id)
            .ok_or_else(|| WorkerError::MissingPublicReference(asset.asset_id.clone()))?;
        let parsed = reqwest::Url::parse(value)
            .map_err(|_| WorkerError::UnsafePublicReference(asset.asset_id.clone()))?;
        let host = parsed.host_str().unwrap_or_default().to_ascii_lowercase();
        let blocked = [".local", ".localhost", ".internal", ".test", ".example", ".invalid", ".home.arpa"];
        if parsed.scheme() != "https" || host.is_empty() || host == "localhost"
            || blocked.iter().any(|suffix| host.ends_with(suffix))
            || host.parse::<std::net::IpAddr>().is_ok()
            || !parsed.username().is_empty() || parsed.password().is_some()
        {
            return Err(WorkerError::UnsafePublicReference(asset.asset_id.clone()));
        }
        urls.push(value.clone());
    }
    Ok(urls)
}

/// Errors from the end-to-end Agnes shot execution boundary.
#[derive(Debug, Error)]
pub enum AgnesShotExecutionError {
    #[error(transparent)] Worker(#[from] WorkerError),
    #[error(transparent)] Store(#[from] StoreError),
    #[error(transparent)] Request(#[from] GenerationError),
    #[error(transparent)] Adapter(#[from] crate::agnes_adapter::AgnesError),
    #[error("shot job is not queued for the Agnes engine")]
    JobNotQueued,
    #[error("Agnes is not an installed, reviewed, reference-capable engine")]
    EngineNotEnabled,
    #[error("shot job approval record does not match the execution plan")]
    ApprovalRecordMismatch,
    #[error("shot job lifecycle transition failed: {0}")]
    Lifecycle(String),
}

/// Execute one queued text-only Agnes shot and persist its lifecycle result.
/// Reference assets are rejected: this route is only for prompts with no image conditioning.
/// The registry must independently mark the exact free Agnes engine Installed and ReviewedForUse.
pub fn execute_agnes_text_shot(
    store: &mut ShotStore,
    client: &crate::agnes_adapter::AgnesVideoClient,
    plan: &ExecutionPlan,
    registry: &EngineRegistry,
    device: DeviceProfile,
    local_asset_bytes: &std::collections::BTreeMap<String, Vec<u8>>,
    artifact_root: &std::path::Path,
    output_relative_path: &str,
) -> Result<crate::agnes_adapter::AgnesGenerationResult, AgnesShotExecutionError> {
    const ENGINE_ID: &str = "agnes-video-2.5-flash-candidate";
    const MODEL_ID: &str = "agnes-video-2.5-flash";
    let verified_plan = prepare_execution_with_verified_assets(
        store, &plan.job_id, registry, device, local_asset_bytes,
    )?;
    if verified_plan.packet != plan.packet
        || verified_plan.engine.id != plan.engine.id
        || verified_plan.approvals != plan.approvals
        || verified_plan.route.selected_engine_id != plan.route.selected_engine_id
    {
        return Err(AgnesShotExecutionError::ApprovalRecordMismatch);
    }
    let plan = &verified_plan;
    if plan.engine.id != ENGINE_ID
        || plan.engine.runtime != EngineRuntime::Hosted
        || plan.engine.availability != crate::engine_registry::Availability::Installed
        || plan.engine.license_review != crate::engine_registry::LicenseReview::ReviewedForUse
        || !plan.engine.modalities.contains(&EngineModality::TextToVideo)
        || plan.engine.external_processing == false
        || !plan.packet.assets.is_empty()
    {
        return Err(AgnesShotExecutionError::EngineNotEnabled);
    }
    if !plan.approvals.generation || !plan.approvals.license
        || !plan.approvals.hosted_processing || !plan.approvals.cost
    {
        return Err(AgnesShotExecutionError::ApprovalRecordMismatch);
    }
    verify_packet_assets(&plan.packet, local_asset_bytes)?;
    let (width, height) = dimensions(&plan.packet.aspect_ratio)?;
    let request = build_text_generation_request(
        plan, MODEL_ID, &plan.engine.revision, width, height, 24, None,
    )?;
    let policy = crate::generation::ExecutionPolicy {
        runtime: crate::generation::RuntimeKind::Hosted,
        model_enabled: true,
        generation_allowed: plan.approvals.generation,
        license_reviewed: plan.approvals.license
            && plan.engine.license_review == crate::engine_registry::LicenseReview::ReviewedForUse,
        cost_approved: plan.approvals.cost,
        external_generation_confirmed: plan.approvals.hosted_processing,
    };
    policy.authorize()?;

    let (job_packet, mut job) = store.load(&plan.job_id)?;
    if job.state != ShotJobState::Queued || job.engine_id.as_deref() != Some(ENGINE_ID) {
        return Err(AgnesShotExecutionError::JobNotQueued);
    }
    if job.approvals != plan.approvals || !job.hosted || job_packet != plan.packet {
        return Err(AgnesShotExecutionError::ApprovalRecordMismatch);
    }
    job.start().map_err(|_| AgnesShotExecutionError::JobNotQueued)?;
    store.save_job(&job, ShotJobState::Queued)?;

    match client.generate_text_video(&request, &policy, artifact_root, output_relative_path) {
        Ok(result) => {
            let output_uri = result.output_path.to_string_lossy().into_owned();
            job.succeed(output_uri, result.receipt.output_sha256.clone())
                .map_err(|e| AgnesShotExecutionError::Lifecycle(e.to_string()))?;
            store.save_job(&job, ShotJobState::Running)?;
            Ok(result)
        }
        Err(error) => {
            job.fail(error.to_string())
                .map_err(|e| AgnesShotExecutionError::Lifecycle(e.to_string()))?;
            store.save_job(&job, ShotJobState::Running)?;
            Err(AgnesShotExecutionError::Adapter(error))
        }
    }
}

/// Execute one queued reference-conditioned shot and persist its lifecycle result.
/// This is the first function that can make a real hosted request. Callers must
/// invoke it only after the user approved this exact shot for hosted processing,
/// generation, license and cost. The registry must independently mark Agnes
/// Installed and ReviewedForUse; the default candidate catalogue intentionally fails closed.
pub fn execute_agnes_reference_shot(
    store: &mut ShotStore,
    client: &crate::agnes_adapter::AgnesVideoClient,
    plan: &ExecutionPlan,
    registry: &EngineRegistry,
    device: DeviceProfile,
    local_asset_bytes: &std::collections::BTreeMap<String, Vec<u8>>,
    public_urls_by_asset_id: &std::collections::BTreeMap<String, String>,
    artifact_root: &std::path::Path,
    output_relative_path: &str,
) -> Result<crate::agnes_adapter::AgnesGenerationResult, AgnesShotExecutionError> {
    const ENGINE_ID: &str = "agnes-video-2.5-flash-candidate";
    const MODEL_ID: &str = "agnes-video-2.5-flash";
    // Never trust a caller-constructed ExecutionPlan. Rebuild it from the durable
    // queued job, live registry and device profile, and re-verify the local bytes.
    let verified_plan = prepare_execution_with_verified_assets(
        store, &plan.job_id, registry, device, local_asset_bytes,
    )?;
    if verified_plan.packet != plan.packet
        || verified_plan.engine.id != plan.engine.id
        || verified_plan.approvals != plan.approvals
        || verified_plan.route.selected_engine_id != plan.route.selected_engine_id
    {
        return Err(AgnesShotExecutionError::ApprovalRecordMismatch);
    }
    let plan = &verified_plan;
    if plan.engine.id != ENGINE_ID
        || plan.engine.runtime != EngineRuntime::Hosted
        || plan.engine.availability != crate::engine_registry::Availability::Installed
        || plan.engine.license_review != crate::engine_registry::LicenseReview::ReviewedForUse
        || !plan.engine.supports_reference_images
        || !plan.engine.modalities.contains(&EngineModality::ImageToVideo)
        || !plan.engine.external_processing
    {
        return Err(AgnesShotExecutionError::EngineNotEnabled);
    }
    if !plan.approvals.generation || !plan.approvals.license
        || !plan.approvals.hosted_processing || !plan.approvals.cost
    {
        return Err(AgnesShotExecutionError::ApprovalRecordMismatch);
    }
    verify_packet_assets(&plan.packet, local_asset_bytes)?;
    let image_urls = public_reference_urls(plan, public_urls_by_asset_id)?;
    if image_urls.is_empty() || image_urls.len() > 5 {
        return Err(WorkerError::TooManyHostedReferences.into());
    }
    let (width, height) = dimensions(&plan.packet.aspect_ratio)?;
    let request = build_reference_generation_request(
        plan, MODEL_ID, &plan.engine.revision, width, height, 24, None,
    )?;
    let policy = crate::generation::ExecutionPolicy {
        runtime: crate::generation::RuntimeKind::Hosted,
        model_enabled: true,
        generation_allowed: plan.approvals.generation,
        license_reviewed: plan.approvals.license
            && plan.engine.license_review == crate::engine_registry::LicenseReview::ReviewedForUse,
        cost_approved: plan.approvals.cost,
        external_generation_confirmed: plan.approvals.hosted_processing,
    };
    policy.authorize()?;

    let (job_packet, mut job) = store.load(&plan.job_id)?;
    if job.state != ShotJobState::Queued || job.engine_id.as_deref() != Some(ENGINE_ID) {
        return Err(AgnesShotExecutionError::JobNotQueued);
    }
    if job.approvals != plan.approvals || job.hosted != (plan.engine.runtime == EngineRuntime::Hosted)
        || job_packet != plan.packet
    {
        return Err(AgnesShotExecutionError::ApprovalRecordMismatch);
    }
    job.start().map_err(|_| AgnesShotExecutionError::JobNotQueued)?;
    store.save_job(&job, ShotJobState::Queued)?;

    match client.generate_reference_video(
        &request, &policy, artifact_root, output_relative_path, &image_urls,
    ) {
        Ok(result) => {
            let output_uri = result.output_path.to_string_lossy().into_owned();
            job.succeed(output_uri, result.receipt.output_sha256.clone())
                .map_err(|e| AgnesShotExecutionError::Lifecycle(e.to_string()))?;
            store.save_job(&job, ShotJobState::Running)?;
            Ok(result)
        }
        Err(error) => {
            let reason = error.to_string();
            job.fail(reason).map_err(|e| AgnesShotExecutionError::Lifecycle(e.to_string()))?;
            store.save_job(&job, ShotJobState::Running)?;
            Err(AgnesShotExecutionError::Adapter(error))
        }
    }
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

#[cfg(test)]
mod tests {
    use super::*;
    use crate::shot_pipeline::{AssetRecord, CharacterPacket};
    use crate::shot_store::ShotStore;

    fn packet() -> ShotPacket {
        ShotPacket {
            schema_version: 1, project_id: "p1".into(), project_title: "Pilot".into(),
            scene_id: "sc1".into(), scene_title: "Scene".into(), shot_id: "s1".into(),
            shot_order: 1, prompt: "A character moves".into(), negative_prompt: None,
            duration_seconds: 5, aspect_ratio: "16:9".into(), location_id: "loc1".into(),
            location_description: "Studio".into(), continuity_rules: vec![],
            continuity_notes: vec![], predecessor_shot_id: None,
            characters: vec![CharacterPacket {
                character_id: "c1".into(), canonical_name: "Mira".into(),
                immutable_identity: "fixed identity".into(), age_description: "adult".into(),
                physical_traits: Default::default(), personality_traits: vec![],
                voice_profile: None, costume_id: "costume1".into(),
                costume_description: "Blue coat".into(), reference_asset_ids: vec!["ref1".into()],
            }],
            assets: vec![AssetRecord { asset_id: "ref1".into(), sha256: "a".repeat(64),
                local_uri: "local://ref1".into(), rights_reviewed: true }],
            required_engine_capabilities: vec!["image_to_video".into()],
        }
    }

    #[test]
    fn text_request_repeats_character_and_location_canon() {
        use crate::engine_registry::{Availability, LicenseReview, RejectedEngine};
        let plan = ExecutionPlan {
            job_id: "job-text-1".into(),
            packet: packet(),
            engine: EngineProfile {
                id: "agnes-video-2.5-flash-candidate".into(),
                name: "Agnes candidate".into(),
                revision: "provider-managed".into(),
                runtime: EngineRuntime::Hosted,
                modalities: vec![EngineModality::TextToVideo],
                availability: Availability::CandidateOnly,
                license_review: LicenseReview::ReviewRequired,
                license_note: "Test fixture".into(),
                requires_gpu: false,
                minimum_ram_mb: None,
                minimum_vram_mb: None,
                max_clip_seconds: Some(12),
                max_width: Some(1280),
                max_height: Some(1280),
                supports_reference_images: true,
                supports_seed: false,
                external_processing: true,
                cost_may_apply: false,
            },
            route: RouteDecision {
                selected_engine_id: Some("agnes-video-2.5-flash-candidate".into()),
                eligible_engine_ids: vec![],
                rejected: Vec::<RejectedEngine>::new(),
            },
            approvals: JobApprovals { generation: true, license: true, hosted_processing: true, cost: true },
        };
        let request = build_text_generation_request(
            &plan, "agnes-video-2.5-flash", "provider-managed", 1280, 720, 24, Some(7)
        ).unwrap();
        assert!(request.prompt.contains("Mira"));
        assert!(request.prompt.contains("fixed identity"));
        assert!(request.prompt.contains("Blue coat"));
        assert!(request.prompt.contains("Studio"));
        assert_eq!(request.modality, GenerationModality::TextToVideo);
        assert_eq!(request.duration_seconds, 5);
        let reference_request = build_reference_generation_request(
            &plan, "agnes-video-2.5-flash", "provider-managed", 1280, 720, 24, Some(7)
        ).unwrap();
        assert_eq!(reference_request.modality, GenerationModality::ImageToVideo);
        assert!(reference_request.prompt.contains("fixed identity"));
        let public_urls = std::collections::BTreeMap::from([
            ("ref1".to_string(), "https://cdn.example.org/mira.png".to_string())
        ]);
        assert_eq!(public_reference_urls(&plan, &public_urls).unwrap(),
            vec!["https://cdn.example.org/mira.png".to_string()]);
        let unsafe_urls = std::collections::BTreeMap::from([
            ("ref1".to_string(), "http://cdn.example.org/mira.png".to_string())
        ]);
        assert!(matches!(public_reference_urls(&plan, &unsafe_urls),
            Err(WorkerError::UnsafePublicReference(id)) if id == "ref1"));
    }

    #[test]
    fn hosted_shot_execution_refuses_unreviewed_candidate_before_network() {
        use crate::agnes_adapter::AgnesVideoClient;
        use crate::engine_registry::{Availability, LicenseReview, RejectedEngine};
        use crate::shot_pipeline::{JobApprovals, ShotJob};
        use tempfile::tempdir;
        let dir = tempdir().unwrap();
        let ffprobe = dir.path().join("ffprobe");
        std::fs::write(&ffprobe, b"placeholder").unwrap();
        let client = AgnesVideoClient::new("test-key".into(), ffprobe,
            std::time::Duration::from_secs(5), std::time::Duration::from_secs(10)).unwrap();
        let mut store = ShotStore::open_in_memory().unwrap();
        let mut p = packet();
        let bytes = b"reference image bytes".to_vec();
        p.assets[0].sha256 = crate::shot_store::sha256_bytes(&bytes);
        let mut job = ShotJob::new("job-candidate", "s1", true);
        store.create(&p, &job).unwrap();
        job.submit_for_approval().unwrap();
        store.save_job(&job, ShotJobState::Draft).unwrap();
        job.approve(JobApprovals { generation: true, license: true, hosted_processing: true, cost: true }).unwrap();
        store.save_job(&job, ShotJobState::AwaitingApproval).unwrap();
        job.queue("agnes-video-2.5-flash-candidate", true).unwrap();
        store.save_job(&job, ShotJobState::Approved).unwrap();
        let plan = ExecutionPlan {
            job_id: job.job_id.clone(), packet: p, engine: EngineProfile {
                id: "agnes-video-2.5-flash-candidate".into(), name: "Agnes candidate".into(),
                revision: "provider-managed".into(), runtime: EngineRuntime::Hosted,
                modalities: vec![EngineModality::ImageToVideo], availability: Availability::CandidateOnly,
                license_review: LicenseReview::ReviewRequired, license_note: "not reviewed".into(),
                requires_gpu: false, minimum_ram_mb: None, minimum_vram_mb: None,
                max_clip_seconds: Some(12), max_width: Some(1280), max_height: Some(1280),
                supports_reference_images: true, supports_seed: true, external_processing: true,
                cost_may_apply: true,
            },
            route: RouteDecision { selected_engine_id: Some("agnes-video-2.5-flash-candidate".into()),
                eligible_engine_ids: vec![], rejected: Vec::<RejectedEngine>::new() },
            approvals: job.approvals,
        };
        let assets = std::collections::BTreeMap::from([("ref1".into(), bytes)]);
        let urls = std::collections::BTreeMap::from([("ref1".into(), "https://cdn.example.org/ref1.png".into())]);
        let registry = EngineRegistry::new(vec![plan.engine.clone()]).unwrap();
        let device = DeviceProfile { ram_mb: Some(4096), vram_mb: None, has_gpu: false, offline_only: false };
        assert!(matches!(execute_agnes_reference_shot(&mut store, &client, &plan, &registry, device,
            &assets, &urls, dir.path(), "shot.mp4"),
            Err(AgnesShotExecutionError::Worker(WorkerError::EngineMismatch))));
        assert_eq!(store.load("job-candidate").unwrap().1.state, ShotJobState::Queued);
    }

    #[test]
    fn aspect_ratio_maps_to_bounded_dimensions() {
        assert_eq!(dimensions("16:9").unwrap(), (1280, 720));
        assert_eq!(dimensions("1:1").unwrap(), (720, 720));
        assert!(dimensions("0:1").is_err());
        assert!(dimensions("bad").is_err());
    }

    #[test]
    fn packet_asset_verification_uses_actual_bytes() {
        let bytes = b"reference image bytes".to_vec();
        let digest = crate::shot_store::sha256_bytes(&bytes);
        let mut p = packet();
        p.assets[0].sha256 = digest;
        let good = std::collections::BTreeMap::from([("ref1".to_string(), bytes.clone())]);
        assert!(verify_packet_assets(&p, &good).is_ok());
        let bad = std::collections::BTreeMap::from([("ref1".to_string(), b"changed".to_vec())]);
        assert!(verify_packet_assets(&p, &bad).is_err());
    }

    #[test]
    fn verified_execution_path_rejects_missing_or_changed_local_assets() {
        use crate::engine_registry::{Availability, LicenseReview};
        use crate::shot_pipeline::{JobApprovals, ShotJob};

        let bytes = b"trusted reference bytes".to_vec();
        let mut p = packet();
        p.assets[0].sha256 = crate::shot_store::sha256_bytes(&bytes);
        let mut store = ShotStore::open_in_memory().unwrap();
        let mut job = ShotJob::new("job-verified", "s1", false);
        store.create(&p, &job).unwrap();
        job.submit_for_approval().unwrap();
        store.save_job(&job, ShotJobState::Draft).unwrap();
        job.approve(JobApprovals { generation: true, license: true, hosted_processing: false, cost: false }).unwrap();
        store.save_job(&job, ShotJobState::AwaitingApproval).unwrap();
        job.queue("local-image-video", true).unwrap();
        store.save_job(&job, ShotJobState::Approved).unwrap();

        let engine = EngineProfile {
            id: "local-image-video".into(), name: "Local test engine".into(), revision: "test-1".into(),
            runtime: EngineRuntime::Local, modalities: vec![EngineModality::ImageToVideo],
            availability: Availability::Installed, license_review: LicenseReview::ReviewedForUse,
            license_note: "Test-only fixture".into(), requires_gpu: false,
            minimum_ram_mb: Some(1024), minimum_vram_mb: None, max_clip_seconds: Some(10),
            max_width: Some(1280), max_height: Some(720), supports_reference_images: true,
            supports_seed: true, external_processing: false, cost_may_apply: false,
        };
        let registry = EngineRegistry::new(vec![engine]).unwrap();
        let device = DeviceProfile { ram_mb: Some(4096), vram_mb: None, has_gpu: false, offline_only: true };

        let missing = std::collections::BTreeMap::new();
        assert!(matches!(
            prepare_execution_with_verified_assets(&store, "job-verified", &registry, device.clone(), &missing),
            Err(WorkerError::AssetDigestMismatch(id)) if id == "ref1"
        ));
        let tampered = std::collections::BTreeMap::from([("ref1".to_string(), b"tampered".to_vec())]);
        assert!(matches!(
            prepare_execution_with_verified_assets(&store, "job-verified", &registry, device.clone(), &tampered),
            Err(WorkerError::AssetDigestMismatch(id)) if id == "ref1"
        ));
        let valid = std::collections::BTreeMap::from([("ref1".to_string(), bytes)]);
        assert!(prepare_execution_with_verified_assets(&store, "job-verified", &registry, device, &valid).is_ok());
    }

    #[test]
    fn worker_refuses_unqueued_jobs() {
        let mut store = ShotStore::open_in_memory().unwrap();
        let p = packet();
        let j = crate::shot_pipeline::ShotJob::new("job1", "s1", false);
        store.create(&p, &j).unwrap();
        let registry = EngineRegistry::new(vec![]).unwrap();
        let device = DeviceProfile { ram_mb: Some(4096), vram_mb: None, has_gpu: false, offline_only: true };
        assert!(matches!(prepare_execution(&store, "job1", &registry, device), Err(WorkerError::NotQueued)));
    }
}
