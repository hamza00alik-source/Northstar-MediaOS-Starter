from pathlib import Path
from uuid import uuid4

from mediaos.models import AssetProvenance, AssetRecord, ProductionRun, RightsStatus, TaskRecord
from mediaos.recovery import build_recovery_report
from mediaos.repository import Repository


def test_recovery_report_detects_stale_run_and_provider_poll_without_mutating(tmp_path):
    db = Repository(tmp_path / "reconcile.sqlite3")
    run = ProductionRun(
        product_id=uuid4(), story_draft_id=uuid4(), job_id=uuid4(),
        stage="render_queued", narrated_task_id="agnes-task-123",
        video_generation_status="submitted",
    )
    db.save("runs", run)
    task = db.enqueue_task(TaskRecord(
        task_type="production.render_storyboard",
        payload={"run_id": str(run.id)},
        idempotency_key=f"production-render:{run.id}",
    ))
    claimed = db.claim_task()
    db.complete_task(task.id, claimed.claim_token, {"output_path": "not persisted"})
    before_run = db.get("runs", run.id)
    before_task = db.get_task(task.id)

    report = build_recovery_report(db, run_id=run.id)
    codes = {issue["code"] for issue in report["issues"]}

    assert report["mode"] == "read_only"
    assert report["external_provider_calls"] is False
    assert report["automatic_repairs"] is False
    assert codes == {"render_task_succeeded_run_stale", "external_video_poll_required"}
    assert db.get("runs", run.id) == before_run
    assert db.get_task(task.id) == before_task


def test_recovery_report_flags_missing_final_video_and_hash_mismatch(tmp_path):
    db = Repository(tmp_path / "final-check.sqlite3")
    output = tmp_path / "final.mp4"
    output.write_bytes(b"changed video")
    run = ProductionRun(
        product_id=uuid4(), story_draft_id=uuid4(), job_id=uuid4(),
        stage="video_ready_for_rights_review", final_video_path=str(output),
    )
    db.save("runs", run)
    asset = AssetRecord(
        job_id=run.job_id, story_draft_id=run.story_draft_id,
        asset_type="video_file", prompt_or_description=str(output),
        sha256="not-the-real-hash",
        provenance=AssetProvenance(
            source="test", licence_basis="test",
            status=RightsStatus.UNREVIEWED,
        ),
    )
    db.save("assets", asset)
    report = build_recovery_report(db)
    assert any(issue["code"] == "final_video_hash_mismatch" for issue in report["issues"])


def test_recovery_report_flags_missing_render_task(tmp_path):
    db = Repository(tmp_path / "missing-task.sqlite3")
    run = ProductionRun(
        product_id=uuid4(), story_draft_id=uuid4(), job_id=uuid4(),
        stage="render_queued",
    )
    db.save("runs", run)
    report = build_recovery_report(db, run_id=run.id)
    assert report["issues"][0]["code"] == "missing_render_task"
