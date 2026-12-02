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

    completed = queue.complete_task(task.id, claimed.claim_token, {"asset_id": "asset-1"})
    assert completed.status == "succeeded"
    assert completed.result == {"asset_id": "asset-1"}
    assert queue.claim_task() is None


def test_failed_task_requeues_then_dead_letters_after_attempt_limit(tmp_path):
    queue = Repository(tmp_path / "queue.sqlite3")
    task = queue.enqueue_task(TaskRecord(
        task_type="transcode", idempotency_key="transcode:job-1", max_attempts=2))
    first = queue.claim_task()
    requeued = queue.fail_task(task.id, first.claim_token, "temporary provider outage")
    assert requeued.status == "queued"
    assert requeued.last_error == "temporary provider outage"

    second = queue.claim_task()
    assert second.attempts == 2
    failed = queue.fail_task(task.id, second.claim_token, "second failure")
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
        queue.complete_task(task.id, uuid4())
    with pytest.raises(ValueError):
        queue.fail_task(uuid4(), uuid4(), "missing")


def test_stale_worker_cannot_complete_or_fail_after_reclaim(tmp_path):
    queue = Repository(tmp_path / "queue.sqlite3")
    task = queue.enqueue_task(TaskRecord(
        task_type="render", idempotency_key="render:fenced"))
    first = queue.claim_task(lease_seconds=60)
    with queue._connect() as connection:
        expired = (now_utc() - timedelta(seconds=5)).isoformat()
        connection.execute("UPDATE work_tasks SET locked_until=? WHERE id=?",
                           (expired, str(task.id)))
        stored = queue.get_task(task.id)
        stored.locked_until = now_utc() - timedelta(seconds=5)
        connection.execute("UPDATE work_tasks SET payload=? WHERE id=?",
                           (stored.model_dump_json(), str(task.id)))
    second = queue.claim_task(lease_seconds=60)
    assert second.claim_token != first.claim_token
    with pytest.raises(ValueError):
        queue.complete_task(task.id, first.claim_token, {"stale": True})
    with pytest.raises(ValueError):
        queue.fail_task(task.id, first.claim_token, "stale failure")
    completed = queue.complete_task(task.id, second.claim_token, {"ok": True})
    assert completed.status == "succeeded"


def test_two_workers_cannot_claim_same_queued_task(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    db = tmp_path / "queue.sqlite3"
    Repository(db).enqueue_task(TaskRecord(
        task_type="single", idempotency_key="single:claim"))
    def claim():
        return Repository(db).claim_task(lease_seconds=60)
    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = list(pool.map(lambda _: claim(), range(2)))
    assert sum(item is not None for item in claims) == 1


def test_task_event_history_is_transactional_and_persistent(tmp_path):
    db = tmp_path / "events.sqlite3"
    queue = Repository(db)
    task = queue.enqueue_task(TaskRecord(
        task_type="audited", idempotency_key="audited:1"))
    claimed = queue.claim_task()
    completed = queue.complete_task(task.id, claimed.claim_token, {"ok": True})
    events = Repository(db).list_task_events(task.id)
    assert [event.event_type for event in events] == [
        "enqueued", "claimed", "completed"
    ]
    assert [event.to_status for event in events] == [
        "queued", "running", "succeeded"
    ]


def test_retry_and_lease_reclaim_are_audited(tmp_path):
    queue = Repository(tmp_path / "events.sqlite3")
    task = queue.enqueue_task(TaskRecord(
        task_type="retry", idempotency_key="retry:1", max_attempts=3))
    first = queue.claim_task(lease_seconds=60)
    queue.fail_task(task.id, first.claim_token, "transient")
    second = queue.claim_task(lease_seconds=60)
    with queue._connect() as connection:
        expired = (now_utc() - timedelta(seconds=5)).isoformat()
        connection.execute("UPDATE work_tasks SET locked_until=? WHERE id=?",
                           (expired, str(task.id)))
        stored = queue.get_task(task.id)
        stored.locked_until = now_utc() - timedelta(seconds=5)
        connection.execute("UPDATE work_tasks SET payload=? WHERE id=?",
                           (stored.model_dump_json(), str(task.id)))
    third = queue.claim_task(lease_seconds=60)
    assert third.claim_token != second.claim_token
    event_types = [event.event_type for event in queue.list_task_events(task.id)]
    assert event_types == ["enqueued", "claimed", "retry_scheduled", "claimed", "lease_reclaimed"]


def test_manual_retry_is_explicit_audited_and_preserves_attempt_history(tmp_path):
    queue = Repository(tmp_path / "manual-retry.sqlite3")
    task = queue.enqueue_task(TaskRecord(
        task_type="manual", idempotency_key="manual:1", max_attempts=1))
    claimed = queue.claim_task()
    failed = queue.fail_task(task.id, claimed.claim_token, "initial failure")
    assert failed.status == "failed"
    retried = queue.retry_failed_task(task.id, additional_attempts=2)
    assert retried.status == "queued"
    assert retried.attempts == 1
    assert retried.max_attempts == 3
    assert retried.last_error == ""
    events = queue.list_task_events(task.id)
    assert events[-1].event_type == "manual_retry"
    assert events[-1].from_status == "failed"
    assert events[-1].to_status == "queued"


def test_manual_retry_rejects_running_or_succeeded_tasks_and_limit_overflow(tmp_path):
    queue = Repository(tmp_path / "manual-retry-guards.sqlite3")
    running = queue.enqueue_task(TaskRecord(
        task_type="running", idempotency_key="running:1"))
    queue.claim_task()
    with pytest.raises(ValueError, match="Only failed"):
        queue.retry_failed_task(running.id)
    dead = queue.enqueue_task(TaskRecord(
        task_type="dead", idempotency_key="dead:1", max_attempts=20))
    # Model a task that has consumed 19 attempts before its final claim.
    with queue._connect() as connection:
        stored = queue.get_task(dead.id)
        stored.attempts = 19
        connection.execute("UPDATE work_tasks SET payload=? WHERE id=?",
                           (stored.model_dump_json(), str(dead.id)))
    claimed = queue.claim_task()
    queue.fail_task(dead.id, claimed.claim_token, "exhausted")
    with pytest.raises(ValueError, match="maximum lifetime"):
        queue.retry_failed_task(dead.id, additional_attempts=1)
    with pytest.raises(ValueError, match="between 1 and 5"):
        queue.retry_failed_task(dead.id, additional_attempts=0)


def test_expired_lease_on_final_attempt_is_dead_lettered_not_reclaimed(tmp_path):
    queue = Repository(tmp_path / "final-expiry.sqlite3")
    task = queue.enqueue_task(TaskRecord(
        task_type="crash", idempotency_key="crash:final", max_attempts=1))
    claimed = queue.claim_task(lease_seconds=60)
    with queue._connect() as connection:
        expired = (now_utc() - timedelta(seconds=5)).isoformat()
        stored = queue.get_task(task.id)
        stored.locked_until = now_utc() - timedelta(seconds=5)
        connection.execute(
            "UPDATE work_tasks SET locked_until=?,payload=? WHERE id=?",
            (expired, stored.model_dump_json(), str(task.id)))
    assert queue.claim_task(lease_seconds=60) is None
    failed = queue.get_task(task.id)
    assert failed.status == "failed"
    assert failed.attempts == 1
    assert failed.claim_token is None
    assert failed.locked_until is None
    assert "final permitted attempt" in failed.last_error
    events = queue.list_task_events(task.id)
    assert [event.event_type for event in events] == [
        "enqueued", "claimed", "dead_lettered"
    ]


def test_live_worker_can_extend_lease_and_stale_token_cannot(tmp_path):
    queue = Repository(tmp_path / "lease-renew.sqlite3")
    task = queue.enqueue_task(TaskRecord(
        task_type="long", idempotency_key="long:renew"))
    claimed = queue.claim_task(lease_seconds=30)
    renewed = queue.extend_task_lease(task.id, claimed.claim_token, lease_seconds=90)
    assert renewed.locked_until > claimed.locked_until
    with pytest.raises(ValueError, match="Cannot renew"):
        queue.extend_task_lease(task.id, uuid4(), lease_seconds=30)
    assert [event.event_type for event in queue.list_task_events(task.id)] == [
        "enqueued", "claimed"
    ]
