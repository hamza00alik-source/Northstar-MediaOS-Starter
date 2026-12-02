"""Durable, local-only production task handlers."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from uuid import UUID

from mediaos.image_quality import ImageQualityError, inspect_image_file
from mediaos.models import ApprovalState, AssetProvenance, AssetRecord, ProductionRun, RightsStatus, TaskRecord, now_utc
from mediaos.rendering import RenderError, render_storyboard
from mediaos.repository import Repository
from mediaos.video_quality import inspect_video_file
from mediaos.worker import TaskWorker


def _approved_images(repository: Repository, run: ProductionRun, draft):
    assets = [a for a in repository.list("assets")
              if a.job_id == run.job_id and a.story_draft_id == run.story_draft_id
              and a.asset_type == "image_file"]
    expected = {shot.shot_number for shot in draft.storyboard}
    if len(assets) != len(expected) or {a.shot_number for a in assets} != expected:
        raise ValueError("Render requires exactly one registered image for every storyboard shot")
    paths = []
    for asset in sorted(assets, key=lambda a: a.shot_number):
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
        if (report["sha256"] != asset.sha256 or report["width"] != asset.image_width
                or report["height"] != asset.image_height or report["byte_size"] != asset.byte_size):
            raise ValueError("A scene image changed after technical QA")
        paths.append(str(Path(asset.prompt_or_description).expanduser().resolve()))
    return paths


def _assets_at_path(repository: Repository, run: ProductionRun, path: Path):
    return [a for a in repository.list("assets")
            if a.job_id == run.job_id and a.story_draft_id == run.story_draft_id
            and a.asset_type == "video_file"
            and Path(a.prompt_or_description).expanduser().resolve() == path]


def _register_existing_output(repository: Repository, run: ProductionRun, path: Path) -> AssetRecord:
    if not path.is_file():
        raise ValueError("Expected local render output is missing")
    report = inspect_video_file(str(path), expected_audio=False)
    if report["quality_status"] != "passed":
        raise RuntimeError("Existing render did not pass FFprobe technical QA: " + report["quality_notes"])
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    matches = _assets_at_path(repository, run, path)
    if len(matches) > 1:
        raise ValueError("Multiple video assets point to the same render; manual reconciliation is required")
    if matches:
        asset = matches[0]
        if asset.sha256 and asset.sha256 != digest:
            raise ValueError("Existing registered video changed after its recorded SHA-256")
        asset.sha256 = digest
        asset.byte_size = report["metadata"].get("file_size_bytes")
        asset.quality_status = report["quality_status"]
        asset.quality_notes = report["quality_notes"]
        asset.video_metadata = report["metadata"]
        repository.save("assets", asset)
        return asset
    asset = AssetRecord(
        job_id=run.job_id, story_draft_id=run.story_draft_id,
        asset_type="video_file", prompt_or_description=str(path), sha256=digest,
        byte_size=report["metadata"].get("file_size_bytes"),
        quality_status=report["quality_status"], quality_notes=report["quality_notes"],
        video_metadata=report["metadata"],
        provenance=AssetProvenance(
            source="Northstar local FFmpeg still-image renderer",
            licence_basis="Derived from individually reviewed source assets; output requires its own review",
            publication_allowed=False, training_allowed=False,
            status=RightsStatus.UNREVIEWED,
            notes="Technical QA is not a rights or creative approval."),
        approval=ApprovalState.PENDING)
    repository.save("assets", asset)
    return asset


def _finalize_run(repository: Repository, run: ProductionRun, path: Path,
                  asset: AssetRecord, subtitle_path: str = "") -> dict:
    run.final_video_path = str(path)
    run.subtitle_path = subtitle_path
    run.video_workflow_mode = "local_ffmpeg"
    run.video_generation_status = "completed"
    run.stage = "video_ready_for_rights_review"
    run.blocker = "Local render passed FFprobe. Review the final video and its rights before approval."
    run.updated_at = now_utc()
    repository.save("runs", run)
    return {"run_id": str(run.id), "asset_id": str(asset.id), "output_path": str(path),
            "subtitle_path": subtitle_path, "quality_status": asset.quality_status,
            "video_metadata": asset.video_metadata, "idempotent_recovery": True}


def render_approved_run(repository: Repository, task: TaskRecord) -> dict:
    """Render approved local media; recover an interrupted deterministic output without rerendering."""
    try:
        run_id = UUID(str(task.payload["run_id"]))
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError("Task payload must contain a valid run_id") from exc
    run = repository.get("runs", run_id)
    if not run:
        raise ValueError("Production run no longer exists")
    output_root = Path(os.getenv("MEDIAOS_OUTPUT_DIR", "mediaos_outputs")).expanduser().resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    output_path = (output_root / f"northstar-{run.id}.mp4").resolve()
    if output_root not in output_path.parents:
        raise ValueError("Output path escaped MEDIAOS_OUTPUT_DIR")

    if run.stage == "video_ready_for_rights_review":
        recorded = Path(run.final_video_path).expanduser().resolve() if run.final_video_path else None
        if not recorded or len(_assets_at_path(repository, run, recorded)) != 1 or not recorded.is_file():
            raise ValueError("Completed run is inconsistent; manual recovery is required")
        report = inspect_video_file(str(recorded), expected_audio=False)
        digest = hashlib.sha256(recorded.read_bytes()).hexdigest()
        asset = _assets_at_path(repository, run, recorded)[0]
        if report["quality_status"] != "passed" or asset.sha256 != digest:
            raise ValueError("Completed run video failed integrity revalidation")
        return {"run_id": str(run.id), "asset_id": str(asset.id),
                "output_path": str(recorded), "idempotent_recovery": True}

    if run.stage not in {"ready_to_render", "render_queued"}:
        raise ValueError(f"Run is not eligible for local rendering: {run.stage}")
    draft = repository.get("drafts", run.story_draft_id)
    if not draft or draft.status != ApprovalState.APPROVED:
        raise ValueError("The story draft must remain approved before rendering")
    image_paths = _approved_images(repository, run, draft)

    matches = _assets_at_path(repository, run, output_path)
    if len(matches) > 1:
        raise ValueError("Multiple video assets point to the deterministic render; manual reconciliation is required")
    if output_path.exists():
        # A crash may occur after FFmpeg writes the file or after the asset is saved.
        asset = _register_existing_output(repository, run, output_path)
        subtitle = str(output_path.with_suffix(".srt")) if output_path.with_suffix(".srt").is_file() else ""
        return _finalize_run(repository, run, output_path, asset, subtitle)
    if matches:
        raise ValueError("A registered render asset exists but its video file is missing")

    try:
        result = render_storyboard(draft, image_paths, str(output_path),
                                   width=1080, height=1920, motion_mode="ken_burns")
    except RenderError:
        raise
    rendered_path = Path(result["output_path"]).expanduser().resolve()
    if rendered_path != output_path:
        raise ValueError("Renderer returned an unexpected output path")
    subtitle = str(result.get("subtitle_path") or "")
    asset = _register_existing_output(repository, run, output_path)
    return _finalize_run(repository, run, output_path, asset, subtitle)


def register_production_handlers(worker: TaskWorker, repository: Repository) -> None:
    worker.register("production.render_storyboard",
                    lambda task: render_approved_run(repository, task))
