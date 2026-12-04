# Northstar Shot Store

The Rust core now includes `shot_store.rs`, a local SQLite persistence layer for per-shot generation jobs.

- Stores the immutable `ShotPacket` snapshot alongside the mutable `ShotJob` lifecycle record.
- Persists jobs across process restarts using SQLite.
- Uses compare-and-swap updates against the expected previous state to reject stale writers.
- Supports loading a job and listing jobs by state.
- Computes SHA-256 from actual asset bytes and provides a verifier for manifest checks.

The store is local-only. It does not invoke generation engines, access remote services, upload assets, or modify model weights. Callers must verify asset bytes before creating an approved packet/job and must use the engine registry and job approval gate before any adapter execution.

This is a persistence foundation, not yet a complete end-to-end generation service. The packet builder should compare manifest digests against character-bible expected digests, and the filesystem adapter must read the bytes and call `verify_asset_digest` before accepting each asset.
