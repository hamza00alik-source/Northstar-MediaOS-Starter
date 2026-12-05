import hashlib
import os
import tempfile
import time
from pathlib import Path
from uuid import UUID
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from mediaos.models import ApprovalState, AssetRecord, Campaign, JobEvent, ModelBenchmark, Product, ProductionJob, ProductionRun, RightsStatus, StoryDraft, StoryIdea, TaskRecord, VideoSceneTask, now_utc
from mediaos.security import protect_public_deployment
from mediaos.providers import CostClass, ProviderBlocked, ProviderPolicy, ProviderDescriptor, assert_provider_allowed
from mediaos.repository import Repository
from mediaos.story_engine import generate_distinct_stories
from mediaos.rendering import RenderError, render_storyboard
from mediaos.visual_planning import build_visual_plan
from mediaos.provider_catalog import provider_catalog
from mediaos.model_registry import ModelRegistryError, assert_model_generation_allowed, get_model, load_registry
from mediaos.comfyui_client import ComfyUIBlocked, ComfyUIClient, ComfyUIServiceError
from mediaos.asset_pipeline import generate_scene_assets
from mediaos.cloudflare_image import CloudflareProviderBlocked, CloudflareWorkersAIImageProvider
from mediaos.image_quality import ImageQualityError, inspect_image_file
from mediaos.agnes_video import AgnesBlocked, AgnesServiceError, AgnesVideoClient
from mediaos.video_assembly import VideoAssemblyError, assemble_video_clips, write_subtitles
from mediaos.video_quality import inspect_video_file
from mediaos.worker import TaskWorker
from mediaos.production_worker import register_production_handlers
from mediaos.recovery import build_recovery_report
from mediaos.cogvideox import CogVideoXBlocked, CogVideoXConfig, CogVideoXError, generate_video

app = FastAPI(title="MediaOS", version="1.8.0",
              description="Independent AI media production control plane")
app.middleware("http")(protect_public_deployment)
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



class SubmitVideoRequest(BaseModel):
    confirm_external_generation: bool = False


class AgnesFlashSceneVideoRequest(BaseModel):
    confirm_external_generation: bool = False
    reference_images: list[str] = Field(default_factory=list, max_length=5)
    aspect_ratio: str = Field(default="16:9", pattern="^(16:9|9:16|1:1|4:3|3:4|21:9)$")


class NarratedVideoRequest(BaseModel):
    confirm_external_generation: bool = False
    segment_duration_seconds: int = Field(default=8, ge=5, le=12)
    voice: str = Field(default="en-US-AriaNeural", min_length=1, max_length=120)


class VideoWorkerRequest(BaseModel):
    max_wait_seconds: int = Field(default=3600, ge=30, le=3600)
    poll_interval_seconds: int = Field(default=15, ge=5, le=60)


def _nearest_agnes_duration(seconds: int) -> int:
    return min((4, 5, 6, 8, 10, 12), key=lambda value: (abs(value - seconds), value))


def _save_video_clip(data: bytes, directory: Path, run_id: UUID, shot_number: int) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    destination = (directory / f"{run_id}-scene-{shot_number}.mp4").resolve()
    if directory.resolve() not in destination.parents:
        raise HTTPException(status_code=500, detail="Video output path escaped the configured directory")
    handle = tempfile.NamedTemporaryFile(dir=directory, prefix=".mediaos-video-", suffix=".tmp", delete=False)
    temporary = Path(handle.name)
    try:
        with handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return destination


def _initialize_video_scenes(run: ProductionRun, draft: StoryDraft) -> None:
    if run.video_scenes:
        return
    plan_scenes = run.visual_plan.get("scenes", [])
    if len(plan_scenes) != len(draft.storyboard):
        raise HTTPException(status_code=409, detail="Visual plan does not match the approved storyboard")
    for plan_scene, shot in zip(plan_scenes, draft.storyboard):
        duration = _nearest_agnes_duration(int(plan_scene.get("duration_seconds", shot.duration_seconds)))
        run.video_scenes.append(VideoSceneTask(
            shot_number=shot.shot_number,
            prompt=str(plan_scene.get("prompt", "")).strip(),
            voiceover=shot.voiceover,
            start_seconds=shot.start_seconds,
            duration_seconds=duration,
        ))
    if any(not scene.prompt for scene in run.video_scenes):
        raise HTTPException(status_code=409, detail="Every video scene requires a visual prompt")


@app.post("/orchestration/runs/{run_id}/submit-video")
def submit_run_video(run_id: UUID, request: SubmitVideoRequest):
    """Submit missing storyboard clips to Agnes only after explicit confirmation and all policy gates."""
    run = store.get("runs", run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Production run not found")
    draft = store.get("drafts", run.story_draft_id)
    if not draft or draft.status != ApprovalState.APPROVED:
        raise HTTPException(status_code=409, detail="Approve the story draft before external video generation")
    if run.stage not in {"visual_assets_required", "video_generation_partial", "video_generation_submitted"}:
        raise HTTPException(status_code=409, detail=f"Run cannot submit video from stage: {run.stage}")
    if not request.confirm_external_generation:
        raise HTTPException(status_code=409, detail="Explicit confirmation of external video generation is required")
    client = AgnesVideoClient()
    try:
        client.config.assert_allowed()
    except AgnesBlocked as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    _initialize_video_scenes(run, draft)
    store.save("runs", run)
    for scene in run.video_scenes:
        if scene.provider_task_id or scene.status not in {"not_submitted", "submission_failed"}:
            continue
        try:
            scene.provider_task_id = client.create_text_to_video(scene.prompt, scene.duration_seconds)
            scene.status = "submitted"
            scene.error = ""
        except (AgnesBlocked, AgnesServiceError, ValueError) as exc:
            scene.status = "submission_failed"
            scene.error = str(exc)[:500]
            run.video_generation_status = "partially_submitted"
            run.stage = "video_generation_partial"
            run.blocker = f"Scene {scene.shot_number} submission failed. Completed submissions are retained; no automatic retry was attempted."
            store.save("runs", run)
            raise HTTPException(status_code=502, detail=run.blocker) from exc
        store.save("runs", run)
    run.video_generation_status = "submitted"
    run.stage = "video_generation_submitted"
    run.blocker = "Agnes tasks submitted. Poll the run to retrieve completed clips."
    run.updated_at = now_utc()
    store.save("runs", run)
    return {
        "run_id": str(run.id),
        "status": run.video_generation_status,
        "submitted_count": sum(bool(scene.provider_task_id) for scene in run.video_scenes),
        "scenes": [scene.model_dump(mode="json") for scene in run.video_scenes],
        "note": "Provider generation was explicitly requested. MediaOS does not automatically retry failed submissions.",
    }



@app.post("/orchestration/runs/{run_id}/submit-agnes-flash-video")
def submit_run_agnes_flash_video(run_id: UUID, request: AgnesFlashSceneVideoRequest):
    """Submit approved storyboard shots to hosted Agnes Flash and persist every video_id."""
    run = store.get("runs", run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Production run not found")
    draft = store.get("drafts", run.story_draft_id)
    if not draft or draft.status != ApprovalState.APPROVED:
        raise HTTPException(status_code=409, detail="Approve the story draft before external video generation")
    if run.stage not in {"visual_assets_required", "video_generation_partial", "video_generation_submitted"}:
        raise HTTPException(status_code=409, detail=f"Run cannot submit video from stage: {run.stage}")
    if not request.confirm_external_generation:
        raise HTTPException(status_code=409, detail="Explicit confirmation of hosted Agnes video generation is required")
    if run.video_workflow_mode not in {"scene_clips", "agnes_flash"} and (run.video_scenes or run.narrated_task_id):
        raise HTTPException(status_code=409, detail="This run already uses a different video workflow. Create a new run to switch providers.")
    client = AgnesCloudVideoClient()
    try:
        client.config.assert_allowed(confirm=True)
    except AgnesCloudBlocked as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    _initialize_video_scenes(run, draft)
    store.save("runs", run)
    for scene in run.video_scenes:
        if scene.provider_task_id or scene.status not in {"not_submitted", "submission_failed"}:
            continue
        try:
            result = client.create_video(
                scene.prompt,
                seconds=scene.duration_seconds,
                mode="reference" if request.reference_images else "text",
                aspect_ratio=request.aspect_ratio,
                images=request.reference_images,
                confirm_external_generation=True,
            )
            scene.provider_task_id = result["video_id"]
            scene.status = "submitted"
            scene.error = ""
        except (AgnesCloudBlocked, AgnesCloudServiceError, ValueError) as exc:
            scene.status = "submission_failed"
            scene.error = str(exc)[:500]
            run.video_generation_status = "partially_submitted"
            run.stage = "video_generation_partial"
            run.video_workflow_mode = "agnes_flash"
            run.blocker = f"Agnes Flash shot {scene.shot_number} submission failed. Existing job IDs are retained; no automatic duplicate submission was attempted."
            store.save("runs", run)
            raise HTTPException(status_code=502, detail=run.blocker) from exc
        run.video_workflow_mode = "agnes_flash"
        store.save("runs", run)
    run.video_generation_status = "submitted"
    run.stage = "video_generation_submitted"
    run.blocker = "Agnes Flash shot jobs submitted. Poll the run to retrieve and assemble completed clips."
    run.updated_at = now_utc()
    store.save("runs", run)
    return {
        "run_id": str(run.id),
        "provider": "agnes-video-2.5-flash",
        "status": run.video_generation_status,
        "submitted_count": sum(bool(scene.provider_task_id) for scene in run.video_scenes),
        "scenes": [scene.model_dump(mode="json") for scene in run.video_scenes],
        "note": "Each shot is an independent 4–12 second generation. The same approved reference images are supplied to every shot when provided. No publication or training is authorized.",
    }


@app.post("/orchestration/runs/{run_id}/submit-narrated-video")
def submit_narrated_run_video(run_id: UUID, request: NarratedVideoRequest):
    """Submit the approved script as one Agnes manuscript task with TTS and subtitles."""
    run = store.get("runs", run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Production run not found")
    draft = store.get("drafts", run.story_draft_id)
    if not draft or draft.status != ApprovalState.APPROVED:
        raise HTTPException(status_code=409, detail="Approve the story draft before narrated video generation")
    if run.stage not in {"visual_assets_required", "video_generation_partial"}:
        raise HTTPException(status_code=409, detail=f"Run cannot submit narrated video from stage: {run.stage}")
    if not request.confirm_external_generation:
        raise HTTPException(status_code=409, detail="Explicit confirmation of external video and TTS generation is required")
    if run.narrated_task_id or run.video_scenes:
        raise HTTPException(status_code=409, detail="This run already has a video workflow. Create a new run to use another workflow.")
    client = AgnesVideoClient()
    try:
        client.assert_tts_allowed()
        task_id = client.create_narrated_manuscript(
            draft.script,
            video_duration=request.segment_duration_seconds,
            voice=request.voice,
            style="Premium documentary product film, credible materials and geography, consistent visual continuity, restrained cinematic lighting, no invented labels, certifications, logos or unsupported claims.",
        )
    except AgnesBlocked as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (AgnesServiceError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    run.video_workflow_mode = "agnes_manuscript"
    run.narrated_task_id = task_id
    run.video_generation_status = "submitted"
    run.stage = "video_generation_submitted"
    run.blocker = "Narrated manuscript task submitted. Agnes is generating scenes, narration and subtitles."
    run.audio_included = False
    run.subtitles_burned_in = False
    run.updated_at = now_utc()
    store.save("runs", run)
    return {
        "run_id": str(run.id),
        "status": "submitted",
        "provider_task_id": task_id,
        "workflow": "agnes_manuscript_with_tts_and_subtitles",
        "note": "The approved Northstar script was sent as the manuscript. Agnes generates scene visuals, narration and subtitles; no publishing occurs.",
    }


@app.post("/orchestration/runs/{run_id}/poll-video")
def poll_run_video(run_id: UUID):
    """Poll persisted Agnes task IDs, download finished clips and assemble the approved script timeline."""
    run = store.get("runs", run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Production run not found")
    if run.video_workflow_mode != "agnes_manuscript" and not run.video_scenes:
        raise HTTPException(status_code=409, detail="No Agnes video tasks have been submitted for this run")
    cloud_mode = run.video_workflow_mode == "agnes_flash"
    if cloud_mode:
        cloud_client = AgnesCloudVideoClient()
        try:
            cloud_client.config.assert_allowed(confirm=True)
        except AgnesCloudBlocked as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        client = None
    else:
        client = AgnesVideoClient()
        try:
            client.config.assert_allowed()
        except AgnesBlocked as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    output_dir = Path(os.getenv("MEDIAOS_VIDEO_DIR", "mediaos_videos")).expanduser().resolve()
    if run.video_workflow_mode == "agnes_manuscript":
        if not run.narrated_task_id:
            raise HTTPException(status_code=409, detail="Narrated Agnes task identifier is missing")
        try:
            state = client.get_task(run.narrated_task_id)
            status = str(state.get("status", "")).lower()
            if status == "completed":
                if not run.final_video_path:
                    data = client.download_video(run.narrated_task_id)
                    final_path = _save_video_clip(data, output_dir, run.id, 0)
                    run.final_video_path = str(final_path)
                    existing = [
                        asset for asset in store.list("assets")
                        if asset.job_id == run.job_id and asset.asset_type == "video_file"
                        and asset.prompt_or_description == str(final_path)
                    ]
                    if not existing:
                        data_hash = hashlib.sha256(data).hexdigest()
                        video_report = inspect_video_file(final_path, expected_audio=True)
                        store.save("assets", AssetRecord(
                            job_id=run.job_id,
                            story_draft_id=run.story_draft_id,
                            asset_type="video_file",
                            prompt_or_description=str(final_path),
                            sha256=data_hash,
                            byte_size=len(data),
                            quality_status=video_report["quality_status"],
                            quality_notes=video_report["quality_notes"] + " Human creative, factuality and rights review is still required.",
                            video_metadata=video_report["metadata"],
                            provenance={
                                "source": "Agnes Video Generator hosted video and TTS pipeline",
                                "rights_holder": "Unverified",
                                "licence_basis": "Hosted video/TTS output; commercial publication rights not yet independently confirmed",
                                "publication_allowed": False,
                                "training_allowed": False,
                                "status": RightsStatus.UNREVIEWED,
                                "notes": "Video and narration were generated by the separately configured Agnes service. No training rights are implied."
                            },
                            approval=ApprovalState.PENDING,
                        ))
                run.video_generation_status = "completed"
                run.stage = "video_ready_for_rights_review"
                run.audio_included = True
                run.subtitles_burned_in = True
                run.blocker = "Narrated AI video completed. Review output rights and creative quality before use."
            elif status == "failed":
                run.video_generation_status = "failed"
                run.stage = "video_generation_failed"
                run.blocker = str(state.get("error") or state.get("current_message") or "Agnes manuscript task failed")[:1000]
            else:
                run.video_generation_status = "in_progress"
                run.blocker = str(state.get("current_message") or f"Agnes manuscript task status: {status or 'pending'}")[:1000]
        except (AgnesBlocked, AgnesServiceError, ValueError) as exc:
            run.video_generation_status = "polling_error"
            run.blocker = str(exc)[:1000]
        run.updated_at = now_utc()
        store.save("runs", run)
        return {
            "run_id": str(run.id),
            "status": run.video_generation_status,
            "stage": run.stage,
            "provider_task_id": run.narrated_task_id,
            "final_video_path": run.final_video_path,
            "audio_included": run.audio_included,
            "subtitles_burned_in": run.subtitles_burned_in,
            "blocker": run.blocker,
        }

    for scene in run.video_scenes:
        if not scene.provider_task_id or scene.status in {"downloaded", "failed"}:
            continue
        try:
            if cloud_mode:
                state = cloud_client.get_video(scene.provider_task_id, confirm_external_generation=True)
                status = str(state.get("status", "")).lower()
                if status == "completed":
                    result_url = state.get("url")
                    if not result_url:
                        raise AgnesCloudServiceError("Agnes marked the shot completed but returned no result URL.")
                    data = cloud_client.download_video(result_url)
                elif status == "failed":
                    scene.status = "failed"
                    scene.error = str(state.get("error") or "Agnes Flash shot failed")[:500]
                    store.save("runs", run)
                    continue
                elif status in {"pending", "queued", "running", "in_progress", "processing"}:
                    scene.status = "running" if status == "in_progress" else status
                    store.save("runs", run)
                    continue
                else:
                    scene.status = "unknown_status"
                    scene.error = f"Unrecognized Agnes Flash status: {status or 'missing'}"
                    store.save("runs", run)
                    continue
            else:
                state = client.get_task(scene.provider_task_id)
                status = str(state.get("status", "")).lower()
                if status == "completed":
                    data = client.download_video(scene.provider_task_id)
                elif status == "failed":
                    scene.status = "failed"
                    scene.error = str(state.get("error") or state.get("current_message") or "Agnes task failed")[:500]
                    store.save("runs", run)
                    continue
                elif status in {"pending", "queued", "running"}:
                    scene.status = status
                    store.save("runs", run)
                    continue
                else:
                    scene.status = "unknown_status"
                    scene.error = f"Unrecognized Agnes task status: {status or 'missing'}"
                    store.save("runs", run)
                    continue
            clip_path = _save_video_clip(data, output_dir, run.id, scene.shot_number)
            scene.local_video_path = str(clip_path)
            scene.status = "downloaded"
            scene.error = ""
        except (AgnesBlocked, AgnesServiceError, ValueError, AgnesCloudBlocked, AgnesCloudServiceError) as exc:
            scene.error = str(exc)[:500]
            # Keep the scene resumable: a later poll can retry status/download retrieval.
            scene.status = "download_pending" if scene.status == "download_pending" else "submitted"
        store.save("runs", run)

    failed = [scene for scene in run.video_scenes if scene.status == "failed"]
    pending = [scene for scene in run.video_scenes if scene.status != "downloaded"]
    if failed:
        run.video_generation_status = "failed"
        run.blocker = f"{len(failed)} Agnes scene task(s) failed. No automatic regeneration was attempted."
        run.stage = "video_generation_failed"
    elif not pending:
        if not run.final_video_path:
            scenes = [
                {"duration_seconds": scene.duration_seconds, "voiceover": scene.voiceover}
                for scene in run.video_scenes
            ]
            subtitle_path = output_dir / f"{run.id}-captions.srt"
            write_subtitles(scenes, subtitle_path)
            final_path = output_dir / f"{run.id}-final.mp4"
            approved_audio_assets = [
                asset for asset in store.list("assets")
                if asset.job_id == run.job_id and asset.asset_type == "audio_file"
                and asset.approval == ApprovalState.APPROVED
                and asset.provenance.status == RightsStatus.APPROVED
                and asset.provenance.publication_allowed
            ]
            if len(approved_audio_assets) > 1:
                raise HTTPException(
                    status_code=409,
                    detail="More than one approved audio asset is attached to this job. Keep one final mixed narration/music track to avoid ambiguous selection.",
                )
            audio_path = None
            if approved_audio_assets:
                audio_asset = approved_audio_assets[0]
                candidate = Path(audio_asset.prompt_or_description).expanduser().resolve()
                if (
                    not candidate.is_file()
                    or not audio_asset.sha256
                    or not audio_asset.byte_size
                    or candidate.stat().st_size != audio_asset.byte_size
                    or hashlib.sha256(candidate.read_bytes()).hexdigest() != audio_asset.sha256
                ):
                    raise HTTPException(
                        status_code=409,
                        detail="Approved audio asset is missing or changed since registration.",
                    )
                audio_path = candidate
            try:
                assembled = assemble_video_clips(
                    [scene.local_video_path for scene in run.video_scenes],
                    final_path, subtitle_path, audio_path=audio_path,
                )
            except VideoAssemblyError as exc:
                run.video_generation_status = "assembly_failed"
                run.stage = "video_assembly_failed"
                run.blocker = str(exc)[:1000]
                run.updated_at = now_utc()
                store.save("runs", run)
                raise HTTPException(status_code=502, detail=run.blocker) from exc
            run.final_video_path = assembled["output_path"]
            run.subtitle_path = str(subtitle_path)
            run.audio_included = assembled["audio_included"]
            run.subtitles_burned_in = assembled["subtitle_burned_in"]
            video_bytes = final_path.read_bytes()
            existing = [
                asset for asset in store.list("assets")
                if asset.job_id == run.job_id and asset.asset_type == "video_file"
                and asset.prompt_or_description == str(final_path)
            ]
            if not existing:
                video_report = inspect_video_file(final_path, expected_audio=audio_path is not None)
                store.save("assets", AssetRecord(
                    job_id=run.job_id,
                    story_draft_id=run.story_draft_id,
                    asset_type="video_file",
                    prompt_or_description=str(final_path),
                    sha256=hashlib.sha256(video_bytes).hexdigest(),
                    byte_size=len(video_bytes),
                    quality_status=video_report["quality_status"],
                    quality_notes=video_report["quality_notes"] + " Human creative, factuality and rights review is still required.",
                    video_metadata=video_report["metadata"],
                    provenance={
                        "source": "Agnes Video Generator hosted video model",
                        "rights_holder": "Unverified",
                        "licence_basis": "Hosted model output; commercial publication rights not yet independently confirmed",
                        "publication_allowed": False,
                        "training_allowed": False,
                        "status": RightsStatus.UNREVIEWED,
                        "notes": "Generated through explicitly enabled local Agnes service. No training rights are implied."
                    },
                    approval=ApprovalState.PENDING,
                ))
        run.video_generation_status = "completed"
        run.stage = "video_ready_for_rights_review"
        run.blocker = "Video assembled with script captions and an SRT sidecar. Review output rights and creative quality before use."
    else:
        run.video_generation_status = "in_progress"
        run.blocker = f"{len(run.video_scenes) - len(pending)} of {len(run.video_scenes)} scene clips downloaded. Poll again to continue."
    run.updated_at = now_utc()
    store.save("runs", run)
    return {
        "run_id": str(run.id),
        "status": run.video_generation_status,
        "stage": run.stage,
        "scenes": [scene.model_dump(mode="json") for scene in run.video_scenes],
        "final_video_path": run.final_video_path,
        "subtitle_path": run.subtitle_path,
        "audio_included": run.audio_included,
        "subtitles_burned_in": run.subtitles_burned_in,
        "blocker": run.blocker,
    }



def _poll_video_worker(run_id: UUID, max_wait_seconds: int, poll_interval_seconds: int) -> None:
    """In-process poll worker. Persisted task IDs remain recoverable if the process restarts."""
    deadline = time.monotonic() + max_wait_seconds
    while time.monotonic() < deadline:
        try:
            result = poll_run_video(run_id)
        except HTTPException as exc:
            run = store.get("runs", run_id)
            if run:
                if run.video_generation_status in {"assembly_failed", "failed"}:
                    return
                run.blocker = f"Background polling stopped: {exc.detail}"[:1000]
                run.video_generation_status = "polling_blocked"
                run.updated_at = now_utc()
                store.save("runs", run)
            return
        if result.get("status") in {"completed", "failed", "assembly_failed"}:
            return
        time.sleep(poll_interval_seconds)
    run = store.get("runs", run_id)
    if run and run.video_generation_status not in {"completed", "failed"}:
        run.video_generation_status = "polling_paused"
        run.blocker = "Automatic polling reached its time limit. Task IDs are saved; restart the worker or poll manually."
        run.updated_at = now_utc()
        store.save("runs", run)


@app.post("/orchestration/runs/{run_id}/start-video-worker")
def start_run_video_worker(run_id: UUID, background_tasks: BackgroundTasks, request: VideoWorkerRequest):
    run = store.get("runs", run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Production run not found")
    if run.video_workflow_mode == "agnes_manuscript":
        if not run.narrated_task_id:
            raise HTTPException(status_code=409, detail="Submit the narrated manuscript before starting automatic polling")
    elif not run.video_scenes or any(not scene.provider_task_id for scene in run.video_scenes):
        raise HTTPException(status_code=409, detail="Submit every scene task before starting automatic polling")
    if run.video_generation_status == "completed":
        return {"run_id": str(run.id), "status": "completed", "note": "Video is already assembled."}
    try:
        if run.video_workflow_mode == "agnes_flash":
            AgnesCloudVideoClient().config.assert_allowed(confirm=True)
        else:
            AgnesVideoClient().config.assert_allowed()
    except (AgnesBlocked, AgnesCloudBlocked) as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    background_tasks.add_task(
        _poll_video_worker, run.id, request.max_wait_seconds, request.poll_interval_seconds
    )
    return {
        "run_id": str(run.id),
        "status": "polling_started",
        "poll_interval_seconds": request.poll_interval_seconds,
        "max_wait_seconds": request.max_wait_seconds,
        "note": "Polling runs in the local MediaOS process. Task IDs are persisted and can be polled manually after a restart.",
    }


@app.get("/orchestration/runs/{run_id}/video", include_in_schema=False)
def download_run_video(run_id: UUID):
    run = store.get("runs", run_id)
    if not run or not run.final_video_path:
        raise HTTPException(status_code=404, detail="Final video is not available")
    path = Path(run.final_video_path).expanduser().resolve()
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Final video file is missing")
    return FileResponse(path, media_type="video/mp4", filename=f"northstar-{run_id}.mp4")


@app.get("/manifest.webmanifest", include_in_schema=False)
def web_manifest():
    return FileResponse(Path(__file__).parent / "static" / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/service-worker.js", include_in_schema=False)
def web_service_worker():
    return FileResponse(
        Path(__file__).parent / "static" / "service-worker.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/"},
    )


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
