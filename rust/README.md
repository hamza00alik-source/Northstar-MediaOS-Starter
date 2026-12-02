# Northstar Rust runtime migration

**Target:** Rust-first and ultimately Python-free MediaOS runtime. Python modules remain temporarily as the verified legacy implementation until each replacement passes parity and regression tests. Do not delete the legacy runtime prematurely.

## Current crate

`northstar-core` contains dependency-free domain primitives for job lifecycle transitions, validated IDs, and separate publication/training rights decisions. It has no network, provider, filesystem, database, or media side effects.

Run:

```bash
cd rust/northstar-core
cargo test --locked
```

## Target stack

- Core/domain and application services: Rust
- HTTP API: Axum
- Serialization and schema validation: Serde + explicit versioned DTOs
- Database: SQLite initially, accessed through a Rust repository layer
- Async work: Tokio, with bounded workers and explicit execution
- Media: FFmpeg/FFprobe invoked through controlled Rust process adapters; Rust-native codecs only where justified
- Image/audio/video metadata and hashing: Rust libraries with fixture-based parity tests
- AI inference: Rust-native runtimes evaluated per model (Candle, Burn, ONNX Runtime bindings); no model is assumed compatible until tested
- Model training: evaluate Burn/Candle and model-specific Rust training support; retain checkpoints, reproducibility, dataset provenance and evaluation gates
- Dashboard: keep the existing frontend contract until the Rust API achieves compatibility

## Migration rules

1. SQLite remains the single source of truth. No parallel production database.
2. Preserve API paths, request/response shapes, persisted records and existing safety gates.
3. Introduce versioned contracts before moving a component across the language boundary.
4. Port one vertical slice at a time and run old/new implementations against the same fixtures.
5. Rust components begin read-only or behind an explicit feature flag; no duplicate queue claims or writes.
6. Do not enable external providers, paid inference, publishing, or training rights as a side effect of the rewrite.
7. Do not remove Python until all production and research workflows have Rust replacements, parity tests pass, and the full regression suite is green.
8. Report any capability that cannot yet be reproduced in Rust; never silently drop it.

## Ordered migration

1. Rust core domain types and CI.
2. Versioned API DTOs and JSON contract fixtures.
3. SQLite repository, transactions, idempotency, lease fencing and audit-event parity.
4. Axum API compatibility with the existing dashboard.
5. Rust worker and recovery state machine.
6. Asset validation, provenance, hashing and FFmpeg/FFprobe adapters.
7. Story/business logic and provider adapters with existing approval gates.
8. Research registry, benchmark scoring and experiment tracking.
9. Evaluate Rust-native inference and training for each Northstar model.
10. Run complete acceptance tests; only then retire Python.
