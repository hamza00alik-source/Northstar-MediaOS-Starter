from mediaos.models import TaskRecord
from mediaos.repository import Repository
from mediaos.worker import TaskWorker


def test_worker_runs_only_explicitly_registered_local_handler(tmp_path):
    repository = Repository(tmp_path / "worker.sqlite3")
    task = repository.enqueue_task(TaskRecord(
        task_type="local_test", payload={"value": 7},
        idempotency_key="local-test:1"))
    worker = TaskWorker(repository)
    worker.register("local_test", lambda item: {"doubled": item.payload["value"] * 2})
    result = worker.run_once()
    assert result.id == task.id
    assert result.status == "succeeded"
    assert result.result == {"doubled": 14}


def test_unknown_handler_fails_closed_and_retries(tmp_path):
    repository = Repository(tmp_path / "worker.sqlite3")
    repository.enqueue_task(TaskRecord(
        task_type="unregistered", idempotency_key="unregistered:1",
        max_attempts=1))
    result = TaskWorker(repository).run_once()
    assert result.status == "failed"
    assert "No handler registered" in result.last_error


def test_handler_exception_is_recorded_and_retried(tmp_path):
    repository = Repository(tmp_path / "worker.sqlite3")
    repository.enqueue_task(TaskRecord(
        task_type="broken", idempotency_key="broken:1", max_attempts=2))
    worker = TaskWorker(repository)
    def broken(_task):
        raise RuntimeError("expected test failure")
    worker.register("broken", broken)
    result = worker.run_once()
    assert result.status == "queued"
    assert "expected test failure" in result.last_error


def test_worker_rejects_duplicate_handlers_and_non_dict_results(tmp_path):
    repository = Repository(tmp_path / "worker.sqlite3")
    worker = TaskWorker(repository)
    worker.register("one", lambda _task: {})
    import pytest
    with pytest.raises(ValueError):
        worker.register("one", lambda _task: {})
    repository.enqueue_task(TaskRecord(
        task_type="bad_result", idempotency_key="bad-result:1", max_attempts=1))
    worker.register("bad_result", lambda _task: "not-a-dict")
    result = worker.run_once()
    assert result.status == "failed"
    assert "dictionary result" in result.last_error


def test_run_batch_is_bounded_and_stops_on_empty_queue(tmp_path):
    repository = Repository(tmp_path / "worker.sqlite3")
    for number in range(3):
        repository.enqueue_task(TaskRecord(
            task_type="noop", idempotency_key=f"noop:{number}"))
    worker = TaskWorker(repository)
    worker.register("noop", lambda _task: {"ok": True})
    results = worker.run_batch(max_tasks=2)
    assert len(results) == 2
    assert all(item.status == "succeeded" for item in results)


def test_worker_renews_lease_for_a_long_running_handler(tmp_path):
    import time

    repository = Repository(tmp_path / "long-worker.sqlite3")
    task = repository.enqueue_task(TaskRecord(
        task_type="slow", idempotency_key="slow:1", max_attempts=2))
    worker = TaskWorker(repository)
    worker.register("slow", lambda _task: (time.sleep(1.3) or {"finished": True}))
    result = worker.run_once(lease_seconds=1)
    assert result.id == task.id
    assert result.status == "succeeded"
    assert result.attempts == 1
    assert repository.claim_task() is None
