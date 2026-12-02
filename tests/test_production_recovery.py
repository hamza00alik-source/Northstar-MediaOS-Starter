from pathlib import Path

import pytest
from PIL import Image

from mediaos import production_worker
from mediaos.image_quality import inspect_image_file
from mediaos.models import (
    ApprovalState, AssetProvenance, AssetRecord, ProductionRun,
    RightsStatus, StoryboardShot, StoryDraft, TaskRecord,
)
from mediaos.repository import Repository


def _interrupted_render_fixture(tmp_path, monkeypatch, asset_already_saved=False):
    db = Repository(tmp_path / "recovery.sqlite3")
    asset_dir = tmp_path / "assets"
    asset_dir.mkdir()
    image_path = asset_dir / "shot-1.png"
    Image.new("RGB", (512, 512), (80, 100, 120)).save(image_path)
    image_report = inspect_image_file(str(image_path))
    draft = StoryDraft(
        product_id=__import__("uuid").uuid4(),
        title="Test story", angle="documentary", source_fact="Verified fact",
        hook="A hook", script="A short script", target_duration_seconds=8,
        storyboard=[StoryboardShot(
            shot_number=1, start_seconds=0, duration_seconds=8,
            voiceover="Narration", visual_prompt="A test visual")],
        status=ApprovalState.APPROVED,
    )
    run = ProductionRun(
        product_id=draft.product_id, story_draft_id=draft.id,
        job_id=__import__("uuid").uuid4(), stage="render_queued",
    )
    db.save("drafts", draft)
    db.save("runs", run)
    db.save("assets", AssetRecord(
        job_id=run.job_id, story_draft_id=draft.id, asset_type="image_file",
        shot_number=1, prompt_or_description=str(image_path),
        sha256=image_report["sha256"], byte_size=image_report["byte_size"],
        image_width=image_report["width"], image_height=image_report["height"],
        quality_status="passed",
        provenance=AssetProvenance(
            source="owned test image", licence_basis="test fixture",
            publication_allowed=True, status=RightsStatus.APPROVED),
        approval=ApprovalState.APPROVED,
    ))
    output_dir = tmp_path / "outputs"
    output_dir.mkdir()
    monkeypatch.setenv("MEDIAOS_OUTPUT_DIR", str(output_dir))
    output_path = output_dir / f"northstar-{run.id}.mp4"
    output_path.write_bytes(b"interrupted-but-present-mp4")
    monkeypatch.setattr(production_worker, "inspect_video_file", lambda *a, **k: {
        "quality_status": "passed", "quality_notes": "fixture passed",
        "metadata": {"file_size_bytes": output_path.stat().st_size,
                     "duration_seconds": 8, "has_audio": False},
    })
    if asset_already_saved:
        import hashlib
        db.save("assets", AssetRecord(
            job_id=run.job_id, story_draft_id=draft.id, asset_type="video_file",
            prompt_or_description=str(output_path),
            sha256=hashlib.sha256(output_path.read_bytes()).hexdigest(),
            byte_size=output_path.stat().st_size, quality_status="passed",
            provenance=AssetProvenance(
                source="Northstar local renderer", licence_basis="test",
                publication_allowed=False, status=RightsStatus.UNREVIEWED),
            approval=ApprovalState.PENDING,
        ))
    monkeypatch.setattr(
        production_worker, "render_storyboard",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("recovery must not rerender")),
    )
    task = TaskRecord(
        task_type="production.render_storyboard",
        payload={"run_id": str(run.id)},
        idempotency_key=f"production-render:{run.id}",
    )
    return db, run, output_path, task


@pytest.mark.parametrize("asset_already_saved", [False, True])
def test_interrupted_local_render_recovers_existing_output_without_rerender(
    tmp_path, monkeypatch, asset_already_saved
):
    db, run, output_path, task = _interrupted_render_fixture(
        tmp_path, monkeypatch, asset_already_saved=asset_already_saved
    )
    result = production_worker.render_approved_run(db, task)
    recovered = db.get("runs", run.id)
    video_assets = [
        a for a in db.list("assets")
        if a.job_id == run.job_id and a.asset_type == "video_file"
    ]
    assert recovered.stage == "video_ready_for_rights_review"
    assert recovered.final_video_path == str(output_path)
    assert len(video_assets) == 1
    assert video_assets[0].approval == ApprovalState.PENDING
    assert video_assets[0].provenance.publication_allowed is False
    assert result["idempotent_recovery"] is True


def test_interrupted_render_refuses_ambiguous_duplicate_asset_records(tmp_path, monkeypatch):
    db, run, output_path, task = _interrupted_render_fixture(
        tmp_path, monkeypatch, asset_already_saved=True
    )
    existing = [a for a in db.list("assets") if a.asset_type == "video_file"][0]
    duplicate = existing.model_copy(deep=True)
    duplicate.id = __import__("uuid").uuid4()
    db.save("assets", duplicate)
    with pytest.raises(ValueError, match="Multiple video assets"):
        production_worker.render_approved_run(db, task)
