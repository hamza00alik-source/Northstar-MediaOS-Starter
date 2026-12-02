"""Read-only reconciliation of persisted production, queue and asset state."""
from __future__ import annotations

import hashlib
from pathlib import Path
from uuid import UUID

from mediaos.models import now_utc
from mediaos.repository import Repository


def build_recovery_report(repository: Repository, run_id: UUID | None = None) -> dict:
    """Describe inconsistencies without mutating records or contacting providers."""
    runs = repository.list("runs")
    tasks = repository.list_tasks()
    assets = repository.list("assets")
    if run_id is not None:
        runs = [run for run in runs if run.id == run_id]
        if not runs:
            raise ValueError("Production run not found")
        run_ids = {run.id for run in runs}
        tasks = [task for task in tasks
                 if task.task_type == "production.render_storyboard"
                 and str(task.payload.get("run_id", "")) in {str(x) for x in run_ids}]
        assets = [asset for asset in assets if asset.job_id == runs[0].job_id]
    run_by_id = {run.id: run for run in runs}
    issues: list[dict] = []
    now = now_utc()

    def add(code: str, severity: str, message: str, run=None,
            task=None, asset=None, action: str = "Inspect records before changing state"):
        issues.append({
            "code": code, "severity": severity, "message": message,
            "run_id": str(run.id) if run else None,
            "task_id": str(task.id) if task else None,
            "asset_id": str(asset.id) if asset else None,
            "suggested_action": action,
        })

    render_tasks_by_run: dict[str, list] = {}
    for task in tasks:
        if task.task_type == "production.render_storyboard":
            rid = str(task.payload.get("run_id", ""))
            render_tasks_by_run.setdefault(rid, []).append(task)
            if _is_uuid(rid) and UUID(rid) not in run_by_id:
                add("orphan_render_task", "warning",
                    "Render task references a production run that no longer exists.",
                    task=task, action="Review the task payload and archive or resolve it manually.")

    for run in runs:
        run_tasks = render_tasks_by_run.get(str(run.id), [])
        run_assets = [a for a in assets
                      if a.job_id == run.job_id and a.story_draft_id == run.story_draft_id]
        videos = [a for a in run_assets if a.asset_type == "video_file"]
        if len(run_tasks) > 1:
            add("duplicate_render_tasks", "critical",
                "More than one local render task references this run.",
                run=run, action="Do not execute either task until the duplicate task records are reconciled.")
        task = run_tasks[0] if run_tasks else None

        if run.stage == "render_queued":
            if task is None:
                add("missing_render_task", "critical",
                    "Run says rendering is queued, but no durable render task exists.",
                    run=run, action="Re-enqueue through the idempotent enqueue-render endpoint after checking approvals.")
            elif task.status == "failed":
                add("render_task_failed", "warning",
                    "The render task is dead-lettered and needs operator review.",
                    run=run, task=task, action="Inspect task events and error, then use the explicit retry endpoint if safe.")
            elif task.status == "succeeded":
                add("render_task_succeeded_run_stale", "critical",
                    "Queue task succeeded but the run has not reached rights review.",
                    run=run, task=task, action="Re-run the idempotent local render handler to reconcile a saved output; do not create a new run.")
            elif task.status == "running" and (not task.locked_until or task.locked_until <= now):
                add("render_lease_expired", "warning",
                    "The worker lease has expired; the durable queue can reclaim the task.",
                    run=run, task=task, action="Invoke one local worker cycle; the task handler will revalidate approvals and recover existing output.")
        elif run.stage == "ready_to_render" and task and task.status in {"queued", "running"}:
            add("queued_task_run_stage_stale", "warning",
                "A render task exists but the run stage was not advanced to render_queued.",
                run=run, task=task, action="Call enqueue-render again; its idempotency key returns the existing task and repairs the run stage.")
        elif run.stage == "video_ready_for_rights_review":
            if len(videos) != 1:
                add("final_video_asset_count", "critical",
                    f"Completed run has {len(videos)} registered video assets; exactly one is expected.",
                    run=run, action="Inspect the output directory and asset records; do not approve or publish.")
            elif not run.final_video_path or Path(run.final_video_path).expanduser().resolve() != Path(videos[0].prompt_or_description).expanduser().resolve():
                add("final_video_path_mismatch", "critical",
                    "Run final_video_path does not match its registered video asset.",
                    run=run, asset=videos[0], action="Manually reconcile the persisted path and asset record.")
            else:
                path = Path(run.final_video_path).expanduser()
                if not path.is_file():
                    add("final_video_missing", "critical",
                        "The registered final video file is missing from disk.",
                        run=run, asset=videos[0], action="Restore the exact file from backup or investigate storage loss; do not regenerate automatically.")
                elif videos[0].sha256:
                    digest = hashlib.sha256(path.read_bytes()).hexdigest()
                    if digest != videos[0].sha256:
                        add("final_video_hash_mismatch", "critical",
                            "The final video bytes no longer match the registered SHA-256.",
                            run=run, asset=videos[0], action="Quarantine the changed file and investigate before any rights review.")
        elif videos and not run.final_video_path:
            add("unlinked_video_asset", "warning",
                "A video asset exists but the production run has no final_video_path.",
                run=run, asset=videos[0], action="Check whether this is an interrupted local render or a provider-generated output; do not infer rights.")

        # External task identifiers are only surfaced for manual/provider polling.
        if run.narrated_task_id and run.video_generation_status in {"submitted", "processing", "pending"}:
            add("external_video_poll_required", "info",
                "An Agnes manuscript task ID is persisted; provider state may need polling.",
                run=run, action="Use the existing poll-video workflow only after its separate provider and terms gates are available; never resubmit automatically.")
        for scene in run.video_scenes:
            if scene.provider_task_id and scene.status not in {"completed", "failed"}:
                add("external_scene_poll_required", "info",
                    f"Scene {scene.shot_number} has a persisted provider task ID and may need polling.",
                    run=run, action="Poll the existing provider task ID; do not submit a duplicate scene.")

    return {
        "checked_at": now.isoformat(),
        "mode": "read_only",
        "external_provider_calls": False,
        "automatic_repairs": False,
        "runs_checked": len(runs),
        "tasks_checked": len(tasks),
        "issues_count": len(issues),
        "issues": issues,
        "note": "This report diagnoses persisted state only. It never changes records, starts workers, polls providers or grants rights.",
    }


def _is_uuid(value: str) -> bool:
    try:
        UUID(value)
        return True
    except (ValueError, TypeError, AttributeError):
        return False
