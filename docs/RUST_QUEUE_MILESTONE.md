# Rust durable queue milestone

## Status

The Rust core now contains an additive SQLite queue implementation in `northstar_core::queue`. It uses the same table names and column layout as the v1 Python repository:

- `work_tasks`
- `work_task_events`
- `records`

The task JSON retains the Python model field names and compatible value shapes, including UUID strings, ISO-8601 timestamps, status strings, retry counters, lease tokens, result/payload objects, and audit metadata.

## Implemented operations

- Idempotent enqueue with transactional acceptance event.
- Read/list tasks.
- Atomic claim using an IMMEDIATE SQLite transaction.
- Lease expiry recovery and final-attempt dead-lettering.
- Lease renewal with ownership and expiry checks.
- Completion and failure guarded by claim token.
- Retry scheduling and bounded explicit operator retry.
- Ordered task event history.
- SQLite schema initialization that does not rewrite existing records.

## Training environment decision

Northstar's production control plane and media orchestration are Rust-first. Model development/training remains a separate, replaceable environment initially using PyTorch-compatible hosted GPU notebooks (for example Kaggle when available). Trained artifacts are versioned and imported through explicit model registry contracts. Training is not a production dependency and must not be triggered by ordinary media jobs.

## Safety and migration boundary

This implementation is additive. It is not yet wired into the production API or worker, and it must not be run concurrently with the Python worker against the same live queue. The next acceptance step is CI execution and expanded compatibility testing against a database fixture produced by the Python implementation. Keep Python intact until API, repository, worker, and media workflows have passed parity and recovery tests.
