import hashlib
import os
from pathlib import Path
from uuid import UUID
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from mediaos.models import ApprovalState, AssetRecord, Campaign, JobEvent, ModelBenchmark, Product, ProductionJob, ProductionRun, RightsStatus, StoryDraft, StoryIdea, TaskRecord, now_utc
from mediaos.providers import CostClass, ProviderBlocked, ProviderPolicy, ProviderDescriptor, assert_provider_allowed
from mediaos.repository import Repository
from mediaos.story_engine import generate_distinct_stories
from mediaos.rendering import RenderError, render_storyboard
from mediaos.visual_planning import build_visual_plan
from mediaos.model_registry import ModelRegistryError, assert_model_generation_allowed, get_model, load_registry
from mediaos.comfyui_client import ComfyUIBlocked, ComfyUIClient, ComfyUIServiceError
from mediaos.image_quality import ImageQualityError, inspect_image_file
from mediaos.worker import TaskWorker
from mediaos.production_worker import register_production_handlers
from mediaos.recovery import build_recovery_report
from mediaos.cogvideox import CogVideoXBlocked, CogVideoXConfig, CogVideoXError, generate_video

app = FastAPI(title="MediaOS", version="1.8.0",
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


class CogVideoXGenerateRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=10000)
    confirm_local_generation: bool = False
    device: str = Field(default="auto", pattern="^(auto|cuda|cpu)$")
    allow_download: bool = False
    allow_slow_cpu: bool = False
    seed: int = Field(default=42, ge=0, le=4294967295)
    steps: int = Field(default=50, ge=1, le=100)


@app.post("/local-models/cogvideox/generate")
def generate_local_cogvideox(request: CogVideoXGenerateRequest, http_request: Request):
    """Run the open CogVideoX checkpoint on loopback only; no hosted inference."""
    if not http_request.client or http_request.client.host not in {"127.0.0.1", "::1", "localhost"}:
        raise HTTPException(status_code=403, detail="Local neural generation endpoint accepts loopback requests only")
    if not request.confirm_local_generation:
        raise HTTPException(status_code=409, detail="Explicit confirmation of local neural generation is required")
    model = get_model("cogvideox-2b")
    if not model:
        raise HTTPException(status_code=503, detail="CogVideoX-2B is missing from the Northstar model registry")
    try:
        assert_model_generation_allowed(
            model, confirm=True, territory="Pakistan",
            publication=False, training=False,
        )
    except ModelRegistryError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    config = CogVideoXConfig(
        output_dir=os.getenv("MEDIAOS_NEURAL_OUTPUT_DIR", "outputs/neural"),
        device=request.device,
        local_files_only=not request.allow_download,
        allow_download=request.allow_download,
        allow_slow_cpu=request.allow_slow_cpu,
        seed=request.seed,
        steps=request.steps,
    )
    try:
        return generate_video(request.prompt, config=config)
    except CogVideoXBlocked as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except CogVideoXError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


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



@app.post("/orchestration/runs/{run_id}/enqueue-render")
def enqueue_local_render(run_id: UUID):
    """Queue a local FFmpeg render only after all story, image and rights gates pass."""
    run = store.get("runs", run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Production run not found")
    if run.stage not in {"ready_to_render", "render_queued"}:
        raise HTTPException(status_code=409, detail="Run must pass story, image QA and publication-rights gates before rendering")
    task = store.enqueue_task(TaskRecord(
        task_type="production.render_storyboard",
        payload={"run_id": str(run.id)},
        idempotency_key=f"production-render:{run.id}",
        max_attempts=2,
    ))
    if task.status in {"failed", "succeeded"} and run.stage == "ready_to_render":
        if task.status == "failed":
            raise HTTPException(status_code=409, detail="The idempotent render task has exhausted retries; inspect task history before creating a new run.")
    if run.stage == "ready_to_render":
        run.stage = "render_queued"
        run.blocker = "Local render is queued. No external AI provider will be called."
        run.updated_at = now_utc()
        store.save("runs", run)
    return {"run": run, "task": task}


@app.get("/work/tasks")
def list_work_tasks(status: str | None = None):
    return store.list_tasks(status=status)


@app.get("/work/tasks/{task_id}/events")
def list_work_task_events(task_id: UUID):
    if not store.get_task(task_id):
        raise HTTPException(status_code=404, detail="Work task not found")
    return store.list_task_events(task_id)



@app.post("/work/tasks/{task_id}/retry")
def retry_failed_work_task(task_id: UUID, additional_attempts: int = 2):
    """Explicitly requeue a dead-letter task; its handler rechecks all gates."""
    try:
        task = store.retry_failed_task(task_id, additional_attempts=additional_attempts)
    except ValueError as exc:
        message = str(exc)
        status = 404 if message == "Task not found" else 409
        raise HTTPException(status_code=status, detail=message) from exc
    return {"task": task, "note": "Manual retry queued. All handler approval and rights checks will run again."}


@app.post("/work/run-once")
def execute_one_local_task():
    """Execute at most one explicitly registered local task; no background polling."""
    worker = TaskWorker(store)
    register_production_handlers(worker, store)
    task = worker.run_once()
    return {"task": task, "note": "Only explicitly registered local handlers are available; provider tasks are not registered."}


@app.get("/recovery/report")
def production_recovery_report(run_id: UUID | None = None):
    """Read-only consistency report; never starts work or contacts external providers."""
    try:
        return build_recovery_report(store, run_id=run_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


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
    elif run.stage == "video_ready_for_rights_review":
        video_assets = [
            asset for asset in store.list("assets")
            if asset.job_id == run.job_id and asset.story_draft_id == run.story_draft_id
            and asset.asset_type == "video_file"
        ]
        if len(video_assets) != 1:
            raise HTTPException(status_code=409, detail="Exactly one assembled video asset must be registered.")
        video_asset = video_assets[0]
        if (video_asset.approval != ApprovalState.APPROVED
                or video_asset.provenance.status != RightsStatus.APPROVED
                or not video_asset.provenance.publication_allowed):
            raise HTTPException(status_code=409, detail="Review the video output rights and approve the video asset before advancing.")
        run.stage = "video_ready_for_review"
        run.blocker = "Output rights review is recorded. Human creative review remains required; nothing is published."
    else:
        raise HTTPException(status_code=409, detail=f"Run cannot advance from stage: {run.stage}")
    from mediaos.models import now_utc
    run.updated_at = now_utc()
    return store.save("runs", run)



@app.get("/orchestration/runs/{run_id}/video", include_in_schema=False)
def download_run_video(run_id: UUID):
    run = store.get("runs", run_id)
    if not run or not run.final_video_path:
        raise HTTPException(status_code=404, detail="Final video is not available")
    path = Path(run.final_video_path).expanduser().resolve()
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Final video file is missing")
    return FileResponse(path, media_type="video/mp4", filename=f"northstar-{run_id}.mp4")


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
    """Northstar is offline-only; model execution is through local runtimes."""
    return {
        "providers": [],
        "message": "No hosted providers are configured. Use the local model registry.",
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
        if asset.asset_type == "video_file" and asset.quality_status != "passed":
            raise HTTPException(status_code=409, detail="Video must pass FFprobe technical QA before rights approval can be recorded.")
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



# Model catalogue and benchmark endpoints are metadata-only. They never invoke inference.
BENCHMARK_SCORE_WEIGHTS = {
    "product_truth": 20, "prompt_adherence": 15, "motion_quality": 15,
    "continuity": 10, "artifacts": 10, "audio": 10,
    "duration_orientation": 5, "runtime_repeatability": 5, "license_clarity": 10,
}
BENCHMARK_SCORE_KEYS = set(BENCHMARK_SCORE_WEIGHTS)


class BenchmarkCreateRequest(BaseModel):
    model_id: str = Field(min_length=1, max_length=100)
    benchmark_name: str = Field(default="himalayan-pink-salt-20-30s", min_length=1, max_length=120)
    prompt: str = Field(
        default="Create an accurate, premium 20-30 second product story about Himalayan pink salt from Pakistan. No invented certifications, health claims, labels or logos.",
        min_length=1, max_length=4000,
    )
    checkpoint: str = Field(default="", max_length=300)
    hardware: dict = Field(default_factory=dict)


class BenchmarkScoreRequest(BaseModel):
    output_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    scores: dict[str, int]
    reviewer_notes: str = Field(default="", max_length=4000)
    runtime_seconds: float | None = Field(default=None, ge=0)


@app.get("/models")
def list_models():
    """List candidate models and their current fail-closed policy state."""
    try:
        return load_registry()
    except ModelRegistryError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/models/{model_id}")
def read_model(model_id: str):
    try:
        model = get_model(model_id)
    except ModelRegistryError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    return model


@app.post("/models/{model_id}/eligibility-check")
def check_model_eligibility(model_id: str, request: dict):
    """Dry-run policy check only; never downloads weights or starts inference."""
    try:
        model = get_model(model_id)
        if not model:
            raise HTTPException(status_code=404, detail="Model not found")
        assert_model_generation_allowed(
            model,
            confirm=bool(request.get("confirm", False)),
            territory=request.get("territory"),
            publication=bool(request.get("publication", False)),
            training=bool(request.get("training", False)),
        )
    except ModelRegistryError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return {"eligible": True, "model_id": model_id, "execution_started": False}


@app.post("/benchmarks", response_model=ModelBenchmark)
def create_model_benchmark(request: BenchmarkCreateRequest):
    model = get_model(request.model_id)
    if not model:
        raise HTTPException(status_code=404, detail="Model not found in registry")
    record = ModelBenchmark(
        model_id=request.model_id,
        benchmark_name=request.benchmark_name,
        prompt=request.prompt,
        checkpoint=request.checkpoint or model.get("checkpoint", ""),
        hardware=request.hardware,
    )
    return store.save("benchmarks", record)


@app.get("/benchmarks", response_model=list[ModelBenchmark])
def list_model_benchmarks():
    return store.list("benchmarks")


@app.get("/benchmarks/{benchmark_id}", response_model=ModelBenchmark)
def read_model_benchmark(benchmark_id: UUID):
    record = store.get("benchmarks", benchmark_id)
    if not record:
        raise HTTPException(status_code=404, detail="Benchmark record not found")
    return record


@app.post("/benchmarks/{benchmark_id}/score", response_model=ModelBenchmark)
def score_model_benchmark(benchmark_id: UUID, request: BenchmarkScoreRequest):
    record = store.get("benchmarks", benchmark_id)
    if not record:
        raise HTTPException(status_code=404, detail="Benchmark record not found")
    if set(request.scores) != BENCHMARK_SCORE_KEYS:
        raise HTTPException(
            status_code=422,
            detail=f"Scores must include exactly: {', '.join(sorted(BENCHMARK_SCORE_KEYS))}",
        )
    if any(value < 1 or value > 5 for value in request.scores.values()):
        raise HTTPException(status_code=422, detail="Every benchmark score must be between 1 and 5")
    record.output_sha256 = request.output_sha256.lower()
    # The API records the supplied digest but does not possess the file to verify it.
    record.output_evidence_verified = False
    record.scores = request.scores
    record.weighted_score = round(sum(request.scores[key] * weight for key, weight in BENCHMARK_SCORE_WEIGHTS.items()) / 100, 2)
    # A screen is not a legal approval: unresolved rights always remain a separate human gate.
    record.quality_screen = (
        "pass_pending_human_review"
        if request.scores["product_truth"] >= 4
        and request.scores["prompt_adherence"] >= 3
        and request.scores["license_clarity"] >= 4
        else "review_required"
    )
    record.reviewer_notes = request.reviewer_notes
    record.runtime_seconds = request.runtime_seconds
    record.status = "scored_unverified_output"
    record.updated_at = now_utc()
    # Publication and training rights deliberately remain false.
    return store.save("benchmarks", record)



@app.get("/execution/comfyui/status")
def comfyui_status():
    """Read-only local ComfyUI connectivity probe; never starts generation."""
    client = ComfyUIClient()
    try:
        return client.status()
    except ComfyUIBlocked as exc:
        return {
            "connected": False,
            "execution_enabled": False,
            "workflow_submission_enabled": False,
            "blocked": True,
            "detail": str(exc),
        }
    except ComfyUIServiceError as exc:
        return {
            "connected": False,
            "execution_enabled": False,
            "workflow_submission_enabled": False,
            "blocked": False,
            "detail": str(exc),
        }

from mediaos.business import build_business_router

# BusinessOS is a separate operating domain within the same local control plane.
# The dependency resolves the current repository at request time (also allowing
# isolated test databases); no external service or payment provider is called.
app.include_router(build_business_router(lambda: store))


# Optional hosted Agnes Video 2.5 Flash provider. The API key is read only by
# the backend process; callers cannot supply credentials in request payloads.
from mediaos.agnes_cloud_video import (
    AgnesCloudBlocked, AgnesCloudServiceError, AgnesCloudVideoClient,
)


class AgnesCloudVideoRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=10000)
    seconds: int = Field(default=5, ge=4, le=12)
    mode: str = Field(default="text", pattern="^(text|reference|keyframe)$")
    aspect_ratio: str = Field(default="16:9", pattern="^(16:9|9:16|1:1|4:3|3:4|21:9)$")
    reference_images: list[str] = Field(default_factory=list, max_length=5)
    first_frame_url: str | None = Field(default=None, max_length=8192)
    last_frame_url: str | None = Field(default=None, max_length=8192)
    confirm_external_generation: bool = False


@app.post("/providers/agnes/video")
def create_agnes_cloud_video(request: AgnesCloudVideoRequest):
    """Submit one explicit, user-confirmed hosted Agnes Video 2.5 Flash job."""
    client = AgnesCloudVideoClient()
    try:
        return client.create_video(
            request.prompt,
            seconds=request.seconds,
            mode=request.mode,
            aspect_ratio=request.aspect_ratio,
            images=request.reference_images,
            first_frame=request.first_frame_url,
            last_frame=request.last_frame_url,
            confirm_external_generation=request.confirm_external_generation,
        )
    except AgnesCloudBlocked as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AgnesCloudServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/providers/agnes/video/{video_id}")
def get_agnes_cloud_video(video_id: str, confirm_external_generation: bool = False):
    """Read one previously submitted Agnes job; never starts a new generation."""
    client = AgnesCloudVideoClient()
    try:
        return client.get_video(video_id, confirm_external_generation=confirm_external_generation)
    except AgnesCloudBlocked as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AgnesCloudServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
