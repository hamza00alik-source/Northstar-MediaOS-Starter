# Rust-first MediaOS migration

**Decision:** Northstar MediaOS is moving from Python to Rust as its primary and eventual sole application/runtime language.

## Why a staged rewrite

The current v1.8.0 repository is a working Python/FastAPI + Pydantic + SQLite control plane. It includes business workflows, model registry and benchmarks, gated Agnes integration, ComfyUI status checks, a durable SQLite queue with fenced leases and heartbeats, interrupted-render recovery, image/video QA, and FFmpeg assembly. Replacing the language must not erase these capabilities or weaken their approval and rights gates.

## Target architecture

- Rust domain and application core.
- Axum HTTP API with compatibility DTOs.
- SQLite repository preserving existing records and transactional semantics.
- Tokio-based explicitly invoked/bounded workers; no unapproved always-on execution.
- Rust media adapters around FFmpeg/FFprobe.
- Rust asset integrity, metadata and validation services.
- Isolated provider adapters with unchanged terms, cost, authorization and rights gates.
- Rust-native model runtimes and training experiments evaluated individually.
- Existing dashboard retained until API compatibility is proven.

## Migration sequence and acceptance gates

### Phase 1 — Foundation
Rust workspace, core domain types, job state transitions, rights decisions, formatting and test CI. No production side effects.

### Phase 2 — Data contracts
Freeze representative JSON fixtures for products, campaigns, drafts, assets, runs, task records, task events, benchmarks and provider tasks. Define schema versions and backward-compatible parsing.

### Phase 3 — Persistence
Port the repository to Rust. Prove SQLite schema compatibility, atomic queue claims, idempotency keys, lease fencing, heartbeats, audit event ordering, retries and crash recovery against the Python baseline. Use copied test databases; never experiment on the user's only production database.

### Phase 4 — API
Port endpoints to Axum. Compare status codes, response bodies, validation behavior and error handling against golden HTTP fixtures. Keep the dashboard unchanged during this phase.

### Phase 5 — Production engine
Port local worker, deterministic recovery, asset checksums, image/video QA and FFmpeg orchestration. Re-run interruption and tamper tests. Rights and human-review gates must remain fail-closed.

### Phase 6 — Business and research
Port story planning, campaign/business workflows, model registry, benchmark scoring, provenance and experiment tracking. Keep external generation disabled unless independently authorized.

### Phase 7 — AI runtime
Evaluate Candle, Burn and ONNX Runtime bindings against each actual model, target hardware and licensing constraints. A Rust application does not make Python-trained weights automatically portable. Validate numerical outputs, memory, speed and CPU/GPU support before adopting a runtime. Build Rust-native training only where model architecture, optimizer, tokenizer, dataset pipeline and checkpoint format are supported and reproducible.

### Phase 8 — Retirement
Remove Python runtime, packaging, scripts and CI only after the Rust implementation passes full regression, API, persistence migration, security and end-to-end production acceptance tests.

## Current verified status

The existing production runtime is still Python. The Rust crate now includes the additive SQLite queue and a pure production lifecycle state machine mirroring the legacy Python run stages. The state machine enforces explicit story and visual approvals, explicit confirmation before external-generation transitions, separate publication/training rights, and explicit failure/retry/cancellation transitions. It does not execute providers or media work and is not wired into the production API. The Rust crate remains a migration foundation, not a replacement for the API, full repository, worker, AI training, providers or media workflows. No production feature is considered migrated merely because a Rust file exists.
