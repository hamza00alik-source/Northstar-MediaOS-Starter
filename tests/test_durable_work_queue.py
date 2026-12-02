from datetime import timedelta
from uuid import uuid4

import pytest

from mediaos.models import TaskRecord, now_utc
from mediaos.repository import Repository


def test_enqueue_is_idempotent_and_survives_restart(tmp_path):
    db = tmp_path / "queue.sqlite3"
    queue = Repository(db)
    first = queue.enqueue_task(TaskRecord(
        task_type="render_video", payload={"run_id": "run-1"},
        idempotency_key="render:run-1"))
    duplicate = queue.enqueue_task(TaskRecord(
        task_type="render_video", payload={"run_id": "run-1"},
        idempotency_key="render:run-1"))
    assert duplicate.id == first.id
    assert len(Repository(db).list_tasks()) == 1


def test_claim_is_atomic_and_task_completes(tmp_path):
    queue = Repository(tmp_path / "queue.sqlite3")
    task = queue.enqueue_task(TaskRecord(
        task_type="generate_scene", idempotency_key="scene:run-1:1"))
    claimed = queue.claim_task(lease_seconds=60)
    assert claimed.id == task.id
    assert claimed.status == "running"
    assert claimed.attempts == 1
    assert queue.claim_task() is None

    completed = queue.complete_task(task.id, {"asset_id": "asset-1"})
    assert completed.status == "succeeded"
    assert completed.result == {"asset_id": "asset-1"}
    assert queue.claim_task() is None


def test_failed_task_requeues_then_dead_letters_after_attempt_limit(tmp_path):
    queue = Repository(tmp_path / "queue.sqlite3")
    task = queue.enqueue_task(TaskRecord(
        task_type="transcode", idempotency_key="transcode:job-1", max_attempts=2))
    first = queue.claim_task()
    requeued = queue.fail_task(task.id, "temporary provider outage")
    assert requeued.status == "queued"
    assert requeued.last_error == "temporary provider outage"

    second = queue.claim_task()
    assert second.attempts == 2
    failed = queue.fail_task(task.id, "second failure")
    assert failed.status == "failed"
    assert queue.claim_task() is None


def test_expired_worker_lease_can_be_reclaimed(tmp_path):
    queue = Repository(tmp_path / "queue.sqlite3")
    task = queue.enqueue_task(TaskRecord(
        task_type="assemble", idempotency_key="assemble:run-2"))
    first = queue.claim_task(lease_seconds=60)
    with queue._connect() as connection:
        expired = (now_utc() - timedelta(seconds=5)).isoformat()
        connection.execute(
            "UPDATE work_tasks SET locked_until=? WHERE id=?",
            (expired, str(task.id)))
        stored = queue.get_task(task.id)
        stored.locked_until = now_utc() - timedelta(seconds=5)
        connection.execute(
            "UPDATE work_tasks SET payload=? WHERE id=?",
            (stored.model_dump_json(), str(task.id)))

    recovered = queue.claim_task(lease_seconds=60)
    assert recovered.id == first.id
    assert recovered.attempts == 2


def test_invalid_task_transitions_are_rejected(tmp_path):
    queue = Repository(tmp_path / "queue.sqlite3")
    task = queue.enqueue_task(TaskRecord(
        task_type="noop", idempotency_key="noop:1"))
    with pytest.raises(ValueError):
        queue.complete_task(task.id)
    with pytest.raises(ValueError):
        queue.fail_task(uuid4(), "missing")
