"""Provider-independent durable task dispatcher with lease heartbeats.

Handlers are registered explicitly by the embedding application. This module
never discovers providers or starts a persistent polling service.
"""
from __future__ import annotations

from collections.abc import Callable
from threading import Event, Thread
from typing import Any

from mediaos.models import TaskRecord
from mediaos.repository import Repository

TaskHandler = Callable[[TaskRecord], dict[str, Any]]


class TaskWorker:
    def __init__(self, repository: Repository):
        self.repository = repository
        self._handlers: dict[str, TaskHandler] = {}

    def register(self, task_type: str, handler: TaskHandler) -> None:
        task_type = task_type.strip()
        if not task_type:
            raise ValueError("task_type must not be blank")
        if task_type in self._handlers:
            raise ValueError(f"Handler already registered for task type: {task_type}")
        self._handlers[task_type] = handler

    def _start_lease_heartbeat(self, task: TaskRecord, lease_seconds: int):
        stop = Event()
        interval = max(0.05, lease_seconds / 3)
        lost = Event()

        def renew():
            while not stop.wait(interval):
                try:
                    self.repository.extend_task_lease(
                        task.id, task.claim_token, lease_seconds=lease_seconds)
                except Exception:
                    lost.set()
                    return

        thread = Thread(target=renew, name=f"mediaos-lease-{task.id}", daemon=True)
        thread.start()
        return stop, thread, lost

    def run_once(self, lease_seconds: int = 300) -> TaskRecord | None:
        """Claim and execute at most one task, renewing its lease while active."""
        if lease_seconds < 1 or lease_seconds > 86400:
            raise ValueError("lease_seconds must be between 1 and 86400")
        task = self.repository.claim_task(lease_seconds=lease_seconds)
        if task is None:
            return None
        handler = self._handlers.get(task.task_type)
        if handler is None:
            return self.repository.fail_task(
                task.id, task.claim_token,
                f"No handler registered for task type: {task.task_type}")
        stop, heartbeat, lease_lost = self._start_lease_heartbeat(task, lease_seconds)
        try:
            result = handler(task)
            if not isinstance(result, dict):
                raise TypeError("Task handlers must return a dictionary result")
        except Exception as exc:
            stop.set()
            heartbeat.join(timeout=1)
            try:
                return self.repository.fail_task(task.id, task.claim_token, repr(exc))
            except ValueError:
                # A reclaimed lease must never be overwritten by this worker.
                raise
        finally:
            stop.set()
            heartbeat.join(timeout=1)
        if lease_lost.is_set():
            raise RuntimeError("Task lease was lost while the handler was running; result was not committed")
        return self.repository.complete_task(task.id, task.claim_token, result)

    def run_batch(self, max_tasks: int = 10, lease_seconds: int = 300) -> list[TaskRecord]:
        """Run a bounded batch; no persistent polling loop is started."""
        if max_tasks < 1 or max_tasks > 100:
            raise ValueError("max_tasks must be between 1 and 100")
        completed_or_failed: list[TaskRecord] = []
        for _ in range(max_tasks):
            task = self.run_once(lease_seconds=lease_seconds)
            if task is None:
                break
            completed_or_failed.append(task)
            if task.status == "queued":
                break
        return completed_or_failed
