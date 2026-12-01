import os
from pathlib import Path
from uuid import UUID
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from mediaos.models import ApprovalState, AssetRecord, Campaign, JobEvent, Product, ProductionJob, ProductionRun, RightsStatus, StoryDraft, StoryIdea
from mediaos.providers import CostClass, ProviderBlocked, ProviderPolicy, ProviderDescriptor, assert_provider_allowed
from mediaos.repository import Repository
from mediaos.story_engine import generate_distinct_stories
from mediaos.rendering import RenderError, render_storyboard
from mediaos.visual_planning import build_visual_plan
from mediaos.provider_catalog import provider_catalog
from mediaos.asset_pipeline import generate_scene_assets
from mediaos.cloudflare_image import CloudflareProviderBlocked, CloudflareWorkersAIImageProvider
from mediaos.image_quality import ImageQualityError, inspect_image_file

app = FastAPI(title="MediaOS", version="1.2.1",
              description="Independent AI media production control plane")
store = Repository(os.getenv("MEDIAOS_DB_PATH", "mediaos.db"))


def _asset_integrity_matches(asset: AssetRecord) -> bool:
    if asset.quality_status != "passed" or not asset.sha256:
        return False
    try:
        report = inspect_image_file(asset.prompt_or_description)
    except ImageQualityError:
        return False
    return (
        report["sha256"] == asset.sha256
        and report["width"] == asset.image_width
        and report["height"] == asset.image_height
        and report["byte_size"] == asset.byte_size
    )


class ProviderCheck(BaseModel):
    cost: CostClass
    terms_reviewed: bool = False
    commercial_use_allowed: bool = False
    user_approved: bool = False


class VisualPlanRequest(BaseModel):
    visual_style: str = Field(default="Premium documentary product cinematography, photorealistic, natural materials, credible geography, restrained color grading, soft directional light, high detail, no text, no logos, no watermark.", min_length=1, max_length=1000)


class StoryGenerationRequest(BaseModel):
    product_id: UUID
    campaign_id: UUID | None = None
    count: int = Field(default=3, ge=1, le=12)
    duration_seconds: int = Field(default=25, ge=5, le=180)




class ProductionRunRequest(BaseModel):
    product_id: UUID
    campaign_id: UUID | None = None
    duration_seconds: int = Field(default=25, ge=5, le=180)
    visual_style: str = Field(default="Premium documentary product cinematography, photorealistic, natural materials, credible geography, restrained color grading, soft directional light, high detail, no text, no logos, no watermark.", min_length=1, max_length=1000)


@app.post("/orchestration/runs", response_model=ProductionRun)
def create_production_run(request: ProductionRunRequest):
    """Create a complete local production plan; never calls external providers."""
    product = store.get("products", request.product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    if request.campaign_id:
        campaign = store.get("campaigns", request.campaign_id)
        if not campaign or campaign.product_id != product.id:
            raise HTTPException(status_code=404, detail="Campaign not found for this product")
    existing = [draft for draft in store.list("drafts") if draft.product_id == product.id]
    try:
        drafts = generate_distinct_stories(product, 1, request.duration_seconds, existing, request.campaign_id)
        if not drafts:
            raise ValueError("No sufficiently distinct story angle remains; review existing drafts.")
        draft = store.save("drafts", drafts[0])
        job = store.save("jobs", ProductionJob(
            product_id=product.id, story_title=draft.title,
            target_duration_seconds=draft.target_duration_seconds))
        plan = build_visual_plan(draft, request.visual_style)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    run = ProductionRun(product_id=product.id, story_draft_id=draft.id, job_id=job.id,
                        visual_plan=plan.model_dump(mode="json"),
                        blocker="Approve or reject the generated story draft.")
    return store.save("runs", run)


@app.get("/orchestration/runs", response_model=list[ProductionRun])
def list_production_runs():
    return store.list("runs")


@app.get("/orchestration/runs/{run_id}", response_model=ProductionRun)
def get_production_run(run_id: UUID):
    run = store.get("runs", run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Production run not found")
    return run


@app.post("/orchestration/runs/{run_id}/advance", response_model=ProductionRun)
def advance_production_run(run_id: UUID):
    """Advance only local planning states; this endpoint never generates or renders media."""
    run = store.get("runs", run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Production run not found")
    draft = store.get("drafts", run.story_draft_id)
    if run.stage == "story_approval_required":
        if draft.status == ApprovalState.REJECTED:
            run.stage = "cancelled"
            run.blocker = "Story draft was rejected."
        elif draft.status != ApprovalState.APPROVED:
            raise HTTPException(status_code=409, detail="Approve the story draft before advancing.")
        else:
            run.stage = "visual_assets_required"
            run.blocker = "Scene images are not yet available. Provider generation remains separately gated."
    elif run.stage == "visual_assets_required":
        assets = [asset for asset in store.list("assets")
                  if asset.job_id == run.job_id and asset.story_draft_id == run.story_draft_id
                  and asset.asset_type == "image_file"]
        expected = len(draft.storyboard)
        if len(assets) != expected:
            raise HTTPException(status_code=409, detail=f"Requires exactly {expected} registered scene image(s); found {len(assets)}.")
        shot_numbers = [asset.shot_number for asset in assets]
        expected_shots = {shot.shot_number for shot in draft.storyboard}
        if set(shot_numbers) != expected_shots or len(shot_numbers) != len(expected_shots):
            raise HTTPException(status_code=409, detail="Scene images must map one-to-one to every storyboard shot.")
        if any(not _asset_integrity_matches(asset) for asset in assets):
            raise HTTPException(status_code=409, detail="Every scene image must pass technical QA and remain unchanged since inspection.")
        if any(asset.approval != ApprovalState.APPROVED or
               asset.provenance.status != RightsStatus.APPROVED or
               not asset.provenance.publication_allowed for asset in assets):
            raise HTTPException(status_code=409, detail="Every scene image needs explicit publication-rights approval.")
        run.stage = "ready_to_render"
        run.blocker = "Ready for a separately requested local FFmpeg render."
    else:
        raise HTTPException(status_code=409, detail=f"Run cannot advance from stage: {run.stage}")
    from mediaos.models import now_utc
    run.updated_at = now_utc()
    return store.save("runs", run)


@app.get("/dashboard", include_in_schema=False)
def dashboard():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/")
def root():
    return {"service": "MediaOS", "dashboard": "/dashboard", "api_docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok", "service": "mediaos", "version": "1.2.1", "storage": "sqlite"}


@app.get("/providers")
def list_providers():
    """Only verified, implemented providers may be listed as available."""
    return {
        "providers": provider_catalog(),
        "message": "Image and video provider adapters are documented but blocked pending terms, rights, local service and explicit approval.",
        "generation_enabled": False,
    }


@app.post("/visual-plans/{draft_id}")
def create_visual_plan(draft_id: UUID, request: VisualPlanRequest):
    draft = store.get("drafts", draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Story draft not found")
    try:
        return build_visual_plan(draft, request.visual_style)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/products", response_model=Product)
def create_product(product: Product):
    return store.save("products", product)


@app.get("/products", response_model=list[Product])
def list_products():
    return store.list("products")


@app.post("/campaigns", response_model=Campaign)
def create_campaign(campaign: Campaign):
    if not store.exists("products", campaign.product_id):
        raise HTTPException(status_code=404, detail="Product not found")
    return store.save("campaigns", campaign)


@app.get("/campaigns", response_model=list[Campaign])
def list_campaigns():
    return store.list("campaigns")


@app.post("/stories", response_model=StoryIdea)
def create_story(story: StoryIdea):
    if not store.exists("products", story.product_id):
        raise HTTPException(status_code=404, detail="Product not found")
    if story.campaign_id and not store.exists("campaigns", story.campaign_id):
        raise HTTPException(status_code=404, detail="Campaign not found")
    return store.save("stories", story)


@app.get("/stories", response_model=list[StoryIdea])
def list_stories():
    return store.list("stories")


@app.post("/story-engine/generate", response_model=list[StoryDraft])
def generate_stories(request: StoryGenerationRequest):
    product = store.get("products", request.product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    if request.campaign_id:
        campaign = store.get("campaigns", request.campaign_id)
        if not campaign or campaign.product_id != product.id:
            raise HTTPException(status_code=404, detail="Campaign not found for this product")
    existing = [draft for draft in store.list("drafts") if draft.product_id == product.id]
    try:
        drafts = generate_distinct_stories(product, request.count, request.duration_seconds,
                                           existing, request.campaign_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    for draft in drafts:
        store.save("drafts", draft)
    return drafts


@app.get("/story-engine/drafts", response_model=list[StoryDraft])
def list_story_drafts(product_id: UUID | None = None):
    drafts = store.list("drafts")
    return [draft for draft in drafts if product_id is None or draft.product_id == product_id]


@app.post("/jobs", response_model=ProductionJob)
def create_job(job: ProductionJob):
    if not store.exists("products", job.product_id):
        raise HTTPException(status_code=404, detail="Product not found")
    return store.save("jobs", job)


@app.get("/jobs", response_model=list[ProductionJob])
def list_jobs():
    return store.list("jobs")


@app.post("/providers/{provider_id}/check")
def check_provider(provider_id: str, policy: ProviderCheck):
    try:
        assert_provider_allowed(ProviderPolicy(**policy.model_dump()))
    except ProviderBlocked as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    return {"provider_id": provider_id, "allowed": True,
            "message": "Policy checks passed; provider integration still requires implementation and testing."}


# Human approval and production-preparation workflow.
JOB_TRANSITIONS = {
    "draft": {"queued", "cancelled"},
    "queued": {"preparing", "cancelled"},
    "preparing": {"ready_for_review", "failed", "cancelled"},
    "ready_for_review": {"approved", "rejected"},
    "rejected": {"preparing", "cancelled"},
    "approved": {"completed"},
    "failed": {"queued", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


class DraftDecision(BaseModel):
    decision: ApprovalState


class JobTransition(BaseModel):
    status: str
    note: str = ""


class GenerateImagesRequest(BaseModel):
    story_draft_id: UUID
    confirm_external_generation: bool = False
    visual_style: str = Field(default="", max_length=1000)


class AssetApprovalRequest(BaseModel):
    decision: ApprovalState
    rights_reviewed: bool = False
    publication_allowed: bool = False


class RenderRequest(BaseModel):
    story_draft_id: UUID
    image_paths: list[str] = Field(min_length=1, max_length=12)
    output_path: str
    voiceover_path: str | None = None
    width: int = Field(default=1080, ge=320, le=1920)
    height: int = Field(default=1920, ge=320, le=1920)
    motion_mode: str = Field(default="ken_burns", pattern="^(static|ken_burns)$")
    audio_fade_seconds: float = Field(default=0.25, ge=0, le=2)


@app.patch("/story-engine/drafts/{draft_id}/approval", response_model=StoryDraft)
def decide_draft(draft_id: UUID, decision: DraftDecision):
    draft = store.get("drafts", draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")
    if decision.decision not in {ApprovalState.APPROVED, ApprovalState.REJECTED}:
        raise HTTPException(status_code=422, detail="Decision must be approved or rejected")
    draft.status = decision.decision
    return store.save("drafts", draft)


@app.post("/assets", response_model=AssetRecord)
def register_asset(asset: AssetRecord):
    if not store.exists("jobs", asset.job_id):
        raise HTTPException(status_code=404, detail="Production job not found")
    if asset.story_draft_id and not store.exists("drafts", asset.story_draft_id):
        raise HTTPException(status_code=404, detail="Story draft not found")
    return store.save("assets", asset)


@app.get("/assets", response_model=list[AssetRecord])
def list_assets(job_id: UUID | None = None):
    assets = store.list("assets")
    return [asset for asset in assets if job_id is None or asset.job_id == job_id]


@app.post("/assets/{asset_id}/quality-check", response_model=AssetRecord)
def quality_check_asset(asset_id: UUID):
    asset = store.get("assets", asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    if asset.asset_type != "image_file":
        raise HTTPException(status_code=422, detail="Technical image QA applies only to image_file assets")
    asset_path = Path(asset.prompt_or_description).expanduser().resolve()
    asset_root = Path(os.getenv("MEDIAOS_ASSET_DIR", "mediaos_assets")).expanduser().resolve()
    if asset_root not in asset_path.parents:
        raise HTTPException(status_code=403, detail="Image QA is restricted to files inside MEDIAOS_ASSET_DIR")
    try:
        report = inspect_image_file(asset_path)
    except ImageQualityError as exc:
        asset.quality_status = "failed"
        asset.quality_notes = str(exc)
        asset.sha256 = None
        asset.byte_size = None
        asset.image_width = None
        asset.image_height = None
        asset.visual_inspection_status = "not_checked"
        asset.visual_flags = []
        store.save("assets", asset)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    asset.sha256 = report["sha256"]
    asset.byte_size = report["byte_size"]
    asset.image_width = report["width"]
    asset.image_height = report["height"]
    asset.quality_status = report["quality_status"]
    asset.quality_notes = report["quality_notes"]
    asset.visual_inspection_status = report["visual_inspection_status"]
    asset.visual_flags = report["visual_flags"]
    return store.save("assets", asset)


@app.patch("/assets/{asset_id}/approval", response_model=AssetRecord)
def decide_asset(asset_id: UUID, decision: AssetApprovalRequest):
    asset = store.get("assets", asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    if decision.decision not in {ApprovalState.APPROVED, ApprovalState.REJECTED}:
        raise HTTPException(status_code=422, detail="Decision must be approved or rejected")
    if decision.decision == ApprovalState.APPROVED:
        if not decision.rights_reviewed or not decision.publication_allowed:
            raise HTTPException(status_code=409, detail="Publication approval requires an explicit rights review and publication permission")
        asset.provenance.status = RightsStatus.APPROVED
        asset.provenance.publication_allowed = True
        asset.approval = ApprovalState.APPROVED
    else:
        asset.provenance.status = RightsStatus.REJECTED
        asset.provenance.publication_allowed = False
        asset.approval = ApprovalState.REJECTED
    return store.save("assets", asset)


@app.post("/jobs/{job_id}/generate-images")
def generate_job_images(job_id: UUID, request: GenerateImagesRequest):
    job = store.get("jobs", job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Production job not found")
    if job.status != "preparing":
        raise HTTPException(status_code=409, detail="Job must be in preparing state before image generation")
    if not request.confirm_external_generation:
        raise HTTPException(status_code=409, detail="Explicit confirmation of external image generation is required")
    draft = store.get("drafts", request.story_draft_id)
    if not draft or draft.product_id != job.product_id:
        raise HTTPException(status_code=404, detail="Story draft not found for this job's product")
    if draft.status != ApprovalState.APPROVED:
        raise HTTPException(status_code=409, detail="Story draft must be approved before image generation")
    existing = [asset for asset in store.list("assets")
                if asset.job_id == job_id and asset.story_draft_id == draft.id
                and asset.asset_type == "image_file"]
    if existing:
        raise HTTPException(status_code=409, detail="Image assets already exist for this job and draft; review or remove them before regenerating")
    provider = CloudflareWorkersAIImageProvider()
    try:
        provider.config.assert_allowed()
    except CloudflareProviderBlocked as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    output_dir = os.getenv("MEDIAOS_ASSET_DIR", "mediaos_assets")
    try:
        generated = generate_scene_assets(
            draft, job.id, provider, output_dir, request.visual_style,
            on_asset=lambda asset: store.save("assets", asset),
        )
    except Exception as exc:
        saved = [asset for asset in store.list("assets")
                 if asset.job_id == job_id and asset.story_draft_id == draft.id
                 and asset.asset_type == "image_file"]
        # No automatic retry: completed scene assets remain persisted for recovery.
        raise HTTPException(
            status_code=502,
            detail=f"Image generation stopped; {len(saved)} scene asset(s) were saved. Inspect /assets?job_id={job_id}. No automatic retry was attempted.",
        ) from exc
    return {
        "job_id": str(job_id),
        "story_draft_id": str(draft.id),
        "status": "images_pending_review",
        "generation_count": len(generated),
        "assets": generated,
        "note": "Generated files are stored locally. Each asset remains pending and rights-unreviewed until individually reviewed.",
    }


@app.post("/jobs/{job_id}/transition", response_model=ProductionJob)
def transition_job(job_id: UUID, transition: JobTransition):
    job = store.get("jobs", job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Production job not found")
    allowed = JOB_TRANSITIONS.get(job.status, set())
    if transition.status not in allowed:
        raise HTTPException(status_code=409, detail=f"Invalid job transition: {job.status} -> {transition.status}")
    if transition.status == "ready_for_review":
        related_assets = [asset for asset in store.list("assets") if asset.job_id == job_id]
        if any(asset.approval != ApprovalState.APPROVED or
               asset.provenance.status != RightsStatus.APPROVED or
               not asset.provenance.publication_allowed for asset in related_assets):
            raise HTTPException(status_code=409, detail="All registered assets must be approved for publication before review")
    previous = job.status
    job.status = transition.status
    if transition.status == "failed":
        job.error = transition.note or "Production failed"
    elif transition.status in {"queued", "preparing", "ready_for_review", "approved", "completed"}:
        job.error = None
    store.save("jobs", job)
    store.save("job_events", JobEvent(job_id=job_id, from_status=previous,
                                      to_status=transition.status, note=transition.note))
    return job


@app.get("/jobs/{job_id}/events", response_model=list[JobEvent])
def list_job_events(job_id: UUID):
    if not store.exists("jobs", job_id):
        raise HTTPException(status_code=404, detail="Production job not found")
    return [event for event in store.list("job_events") if event.job_id == job_id]


@app.post("/jobs/{job_id}/render")
def render_job(job_id: UUID, request: RenderRequest):
    job = store.get("jobs", job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Production job not found")
    if job.status != "preparing":
        raise HTTPException(status_code=409, detail="Job must be in preparing state before rendering")
    draft = store.get("drafts", request.story_draft_id)
    if not draft or draft.product_id != job.product_id:
        raise HTTPException(status_code=404, detail="Approved story draft not found for this job's product")
    if draft.status != ApprovalState.APPROVED:
        raise HTTPException(status_code=409, detail="Story draft must be approved before rendering")
    assets = [asset for asset in store.list("assets") if asset.job_id == job_id]
    if any(asset.approval != ApprovalState.APPROVED or
           asset.provenance.status != RightsStatus.APPROVED or
           not asset.provenance.publication_allowed for asset in assets):
        raise HTTPException(status_code=409, detail="Every registered asset must be approved for publication")
    image_assets = [asset for asset in assets if asset.asset_type == "image_file"]
    expected_shots = {shot.shot_number for shot in draft.storyboard}
    if len(request.image_paths) != len(draft.storyboard) or len(image_assets) != len(draft.storyboard):
        raise HTTPException(status_code=422, detail="Provide exactly one registered image per storyboard shot")
    if {asset.shot_number for asset in image_assets} != expected_shots:
        raise HTTPException(status_code=409, detail="Registered images must map one-to-one to storyboard shots")
    if any(not _asset_integrity_matches(asset) for asset in image_assets):
        raise HTTPException(status_code=409, detail="Every scene image must pass technical QA and remain unchanged since inspection")
    approved_image_paths = {
        str(Path(asset.prompt_or_description).expanduser().resolve())
        for asset in image_assets
    }
    requested_paths = [str(Path(path).expanduser().resolve()) for path in request.image_paths]
    if any(path not in approved_image_paths for path in requested_paths):
        raise HTTPException(status_code=403, detail="Each scene image must be registered and approved for publication")
    if request.voiceover_path:
        audio_path = str(Path(request.voiceover_path).expanduser().resolve())
        approved_audio_paths = {
            str(Path(asset.prompt_or_description).expanduser().resolve())
            for asset in assets if asset.asset_type == "audio_file"
        }
        if audio_path not in approved_audio_paths:
            raise HTTPException(status_code=403, detail="Voiceover must be registered and approved for publication")
    try:
        result = render_storyboard(
            draft, requested_paths, request.output_path, request.voiceover_path,
            width=request.width, height=request.height,
            motion_mode=request.motion_mode, audio_fade_seconds=request.audio_fade_seconds
        )
    except RenderError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    transition_job(job_id, JobTransition(status="ready_for_review", note="Local FFmpeg render completed"))
    return {"job_id": str(job_id), "status": "ready_for_review", **result}
