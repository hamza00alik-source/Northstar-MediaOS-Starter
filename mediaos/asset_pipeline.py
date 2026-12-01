"""Local scene-asset pipeline with explicit provider gating and provenance."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Callable, Protocol
from uuid import UUID, uuid4

from mediaos.models import ApprovalState, AssetProvenance, AssetRecord, RightsStatus
from mediaos.visual_planning import VisualPlan, build_visual_plan
from mediaos.image_quality import ImageQualityError, inspect_image_bytes


class ImageProvider(Protocol):
    def generate(self, prompt: str, negative_prompt: str = "", references: list[str] | None = None) -> str: ...
    def fetch_result(self, job_id: str) -> bytes: ...


class AssetPipelineError(RuntimeError):
    pass


def prepare_scene_tasks(draft, visual_style: str = "") -> VisualPlan:
    """Prepare prompts only. This function never contacts a model provider."""
    return build_visual_plan(draft, visual_style) if visual_style else build_visual_plan(draft)


def _image_extension(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return ".webp"
    raise AssetPipelineError("Provider returned an unsupported or invalid image format")


def _store_image(data: bytes, directory: Path, job_id: UUID, shot_number: int) -> Path:
    extension = _image_extension(data)
    directory.mkdir(parents=True, exist_ok=True)
    destination = (directory / f"{job_id}-{shot_number}-{uuid4().hex[:8]}{extension}").resolve()
    if directory.resolve() not in destination.parents:
        raise AssetPipelineError("Asset path escaped the configured storage directory")
    handle = tempfile.NamedTemporaryFile(dir=directory, prefix=".mediaos-", suffix=".tmp", delete=False)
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


def generate_scene_assets(
    draft,
    job_id: UUID,
    provider: ImageProvider,
    output_dir: str | Path,
    visual_style: str = "",
    on_asset: Callable[[AssetRecord], None] | None = None,
) -> list[AssetRecord]:
    """Generate each storyboard scene once and save it as pending/unreviewed.

    Stops at the first provider failure to avoid uncontrolled repeated usage.
    Already completed images remain saved and can be reviewed/recovered.
    """
    plan = prepare_scene_tasks(draft, visual_style)
    directory = Path(output_dir).expanduser().resolve()
    assets: list[AssetRecord] = []
    for scene in plan.scenes:
        task_id = provider.generate(scene.prompt, scene.negative_prompt)
        image_bytes = provider.fetch_result(task_id)
        try:
            quality = inspect_image_bytes(image_bytes)
        except ImageQualityError as exc:
            raise AssetPipelineError(f"Scene {scene.shot_number} failed technical image QA: {exc}") from exc
        path = _store_image(image_bytes, directory, job_id, scene.shot_number)
        asset = AssetRecord(
            job_id=job_id,
            story_draft_id=draft.id,
            asset_type="image_file",
            prompt_or_description=str(path),
            shot_number=scene.shot_number,
            sha256=quality["sha256"],
            byte_size=quality["byte_size"],
            image_width=quality["width"],
            image_height=quality["height"],
            quality_status=quality["quality_status"],
            quality_notes=quality["quality_notes"],
            provenance=AssetProvenance(
                source="Cloudflare Workers AI hosted inference",
                rights_holder="Unknown",
                licence_basis=(
                    "Hosted inference output; FLUX.1 schnell model licence alone "
                    "does not establish hosted-service output rights"
                ),
                publication_allowed=False,
                training_allowed=False,
                status=RightsStatus.UNREVIEWED,
                notes=f"Model: @cf/black-forest-labs/flux-1-schnell; prompt: {scene.prompt}",
            ),
            approval=ApprovalState.PENDING,
        )
        assets.append(asset)
        if on_asset is not None:
            on_asset(asset)
    return assets
