# Durable work queue

The MediaOS repository now includes a SQLite-backed, provider-independent work queue.

## Contract

- `TaskRecord` stores task type, JSON payload, unique idempotency key, status, attempts, retry limit, due time, lease expiry, last error and result.
- `enqueue_task` inserts by unique idempotency key. Repeated submissions return the original task instead of duplicating work.
- `claim_task` uses a SQLite `BEGIN IMMEDIATE` transaction to atomically lease one due task.
- A worker crash does not permanently strand a task: an expired `running` lease can be claimed again.
- `complete_task` accepts only a running task.
- `fail_task` records a bounded error and either requeues within the configured attempt limit or marks the task failed.

## Important boundary

This is queue persistence and lease/recovery logic, not a running worker service. No task is automatically executed, no provider is called, and no new background process or server is required. Worker concurrency, task-specific handlers, cancellation, metrics and API exposure are later milestones.

The queue is local SQLite storage today. Its interface is intentionally provider- and host-independent so a future worker can be selected without changing task semantics.

## Tests

`tests/test_durable_work_queue.py` covers idempotent enqueue, persistence across repository restart, atomic claiming, completion, retry exhaustion, expired lease recovery and invalid transitions.


## Lease fencing

Each claim now receives a fresh random claim token. Completion and failure operations
must present that token, and the repository checks it inside a write transaction.
If a lease expires and another worker reclaims the task, the earlier worker's token
is stale and cannot overwrite the newer worker's result. This protects queue state
from late workers; it cannot undo external side effects already started by a stale
worker, so handlers must still use idempotent external operations where supported.


## Explicit worker dispatcher

`mediaos.worker.TaskWorker` provides a bounded, provider-independent execution
layer. The embedding application must register each task-type handler explicitly.
A missing handler fails closed; exceptions are recorded through the queue retry
policy; successful dictionary results are committed only with the current claim
token. `run_once` handles at most one task and `run_batch` has a hard limit of
100. There is no always-on polling loop, automatic provider discovery, network
access, or external generation in this module. Production handlers must enforce
their own rights, approval, cost and idempotency checks before side effects.


## Production workflow integration: local render

A run can be queued for local FFmpeg rendering only from `ready_to_render`,
after the story is approved and every scene image passes technical QA and has
explicit publication-rights approval. The worker rechecks those conditions at
execution time, renders locally, probes the MP4 with FFprobe, and registers the
result as a pending video asset with publication/training rights disabled.
The output remains blocked until a human reviews the video and separately
approves its rights. The idempotency key prevents duplicate queue entries.
`POST /work/run-once` executes at most one explicitly registered local task;
it is not an always-on service. No AI provider is called by this task.


## Durable task audit events

Queue state changes and their audit events are written in the same SQLite
transaction. The history records enqueue, claim, expired-lease reclaim,
successful completion, retry scheduling and dead-letter failure. Retrieve it
with `GET /work/tasks/{task_id}/events`. This is an append-only event history
for operational traceability; it does not imply that external side effects are
reversible.


## Explicit manual retry

A dead-letter task can be requeued through `POST /work/tasks/{task_id}/retry`.
This is an operator action, not an automatic retry loop. It preserves the prior
attempt count and event history, grants a bounded 1–5 additional attempts, and
enforces a lifetime cap of 20. The task handler runs all approval, integrity,
rights and cost gates again before any side effect. Only tasks in the failed
state can be retried.


## Crash on the final attempt

If a worker process disappears while holding a lease, the task can normally be
reclaimed after lease expiry. There is one terminal case: if the expired claim
already consumed the final permitted attempt, the next queue claim transaction
moves it to the failed/dead-letter state and records a `dead_lettered` event.
It is not handed out again and cannot exceed its configured attempt ceiling.
An operator may then use the explicit manual-retry endpoint, subject to the
existing lifetime attempt cap and handler-level safety checks.


## Lease renewal for long-running work

A worker now renews its current lease in a lightweight heartbeat while its
registered handler is executing. Renewal is fenced by the task ID and current
claim token, and is accepted only before the existing lease expires. This
prevents a healthy long-running local render from being reclaimed merely
because its original lease duration elapsed. Lease renewals update the task
record but do not create a new audit event on every heartbeat, keeping the
event history compact. If renewal fails, the worker will not commit a result
with a stale token. Handlers should still be idempotent because a heartbeat
cannot undo external side effects that occurred before lease loss.

The worker remains bounded and explicitly invoked; the heartbeat is scoped
to one active task and does not create an always-on queue service. Lease
durations are bounded to 1 second through 24 hours.
