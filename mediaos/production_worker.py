"""Durable, local-only production task handlers."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from uuid import UUID

from mediaos.image_quality import ImageQualityError, inspect_image_file
from mediaos.models import (
    ApprovalState, AssetProvenance, AssetRecord, ProductionRun,
    RightsStatus, TaskRecord,
)
from mediaos.rendering import RenderError, render_storyboard
from mediaos.repository import Repository
from mediaos.video_quality import inspect_video_file
from mediaos.worker import TaskWorker


def _approved_images(repository: Repository, run: ProductionRun, draft):
    assets = [
        asset for asset in repository.list("assets")
        if asset.job_id == run.job_id
        and asset.story_draft_id == run.story_draft_id
        and asset.asset_type == "image_file"
    ]
    expected = {shot.shot_number for shot in draft.storyboard}
    if len(assets) != len(expected) or {a.shot_number for a in assets} != expected:
        raise ValueError("Render requires exactly one registered image for every storyboard shot")
    ordered = sorted(assets, key=lambda asset: asset.shot_number)
    paths = []
    for asset in ordered:
        if (asset.approval != ApprovalState.APPROVED
                or asset.provenance.status != RightsStatus.APPROVED
                or not asset.provenance.publication_allowed):
            raise ValueError("Every scene image must retain explicit publication-rights approval")
        if asset.quality_status != "passed" or not asset.sha256:
            raise ValueError("Every scene image must have passed technical image QA")
        try:
            report = inspect_image_file(asset.prompt_or_description)
        except (ImageQualityError, OSError) as exc:
            raise ValueError(f"Approved scene image is no longer valid: {exc}") from exc
        if (report["sha256"] != asset.sha256
                or report["width"] != asset.image_width
                or report["height"] != asset.image_height
                or report["byte_size"] != asset.byte_size):
            raise ValueError("A scene image changed after technical QA")
        paths.append(str(Path(asset.prompt_or_description).expanduser().resolve()))
    return paths


def render_approved_run(repository: Repository, task: TaskRecord) -> dict:
    """Render only a previously approved run; never invokes an AI provider."""
    try:
        run_id = UUID(str(task.payload["run_id"]))
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError("Task payload must contain a valid run_id") from exc
    run = repository.get("runs", run_id)
    if not run:
        raise ValueError("Production run no longer exists")
    existing = [
        asset for asset in repository.list("assets")
        if asset.job_id == run.job_id
        and asset.story_draft_id == run.story_draft_id
        and asset.asset_type == "video_file"
        and asset.prompt_or_description == run.final_video_path
        and run.final_video_path
    ]
    if run.stage == "video_ready_for_rights_review" and len(existing) == 1:
        return {"run_id": str(run.id), "asset_id": str(existing[0].id),
                "output_path": run.final_video_path, "idempotent_recovery": True}
    if run.stage not in {"ready_to_render", "render_queued"}:
        raise ValueError(f"Run is not eligible for local rendering: {run.stage}")
    draft = repository.get("drafts", run.story_draft_id)
    if not draft or draft.status != ApprovalState.APPROVED:
        raise ValueError("The story draft must remain approved before rendering")
    image_paths = _approved_images(repository, run, draft)

    output_root = Path(os.getenv("MEDIAOS_OUTPUT_DIR", "mediaos_outputs")).expanduser().resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    output_path = (output_root / f"northstar-{run.id}.mp4").resolve()
    if output_root not in output_path.parents:
        raise ValueError("Output path escaped MEDIAOS_OUTPUT_DIR")

    try:
        result = render_storyboard(
            draft, image_paths, str(output_path),
            width=1080, height=1920, motion_mode="ken_burns",
        )
    except RenderError:
        raise
    report = inspect_video_file(result["output_path"], expected_audio=False)
    if report["quality_status"] != "passed":
        raise RuntimeError("Rendered video did not pass FFprobe technical QA: " + report["quality_notes"])
    video_sha = hashlib.sha256(Path(result["output_path"]).read_bytes()).hexdigest()
    asset = AssetRecord(
        job_id=run.job_id,
        story_draft_id=run.story_draft_id,
        asset_type="video_file",
        prompt_or_description=result["output_path"],
        sha256=video_sha,
        byte_size=report["metadata"].get("file_size_bytes"),
        quality_status=report["quality_status"],
        quality_notes=report["quality_notes"],
        video_metadata=report["metadata"],
        provenance=AssetProvenance(
            source="Northstar local FFmpeg still-image renderer",
            licence_basis="Derived from individually reviewed source assets; output requires its own review",
            publication_allowed=False,
            training_allowed=False,
            status=RightsStatus.UNREVIEWED,
            notes="Technical QA is not a rights or creative approval.",
        ),
        approval=ApprovalState.PENDING,
    )
    repository.save("assets", asset)
    run.final_video_path = result["output_path"]
    run.subtitle_path = result["subtitle_path"]
    run.video_workflow_mode = "local_ffmpeg"
    run.video_generation_status = "completed"
    run.stage = "video_ready_for_rights_review"
    run.blocker = "Local render passed FFprobe. Review the final video and its rights before approval."
    run.updated_at = run.updated_at.__class__.now(run.updated_at.tzinfo)
    repository.save("runs", run)
    return {
        "run_id": str(run.id), "asset_id": str(asset.id),
        "output_path": result["output_path"],
        "subtitle_path": result["subtitle_path"],
        "quality_status": report["quality_status"],
        "video_metadata": report["metadata"],
    }


def register_production_handlers(worker: TaskWorker, repository: Repository) -> None:
    worker.register(
        "production.render_storyboard",
        lambda task: render_approved_run(repository, task),
    )
