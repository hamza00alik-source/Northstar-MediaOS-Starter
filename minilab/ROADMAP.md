# Northstar MiniLab build roadmap

## Phase 0 — laboratory foundation
- [x] CPU-only deterministic training and evaluation loop
- [x] Checkpoint serialization and offline inference CLI
- [x] Unit tests and CI workflow
- [x] Model card and synthetic-data disclosure
- [ ] Rust inference parity for the first model
- [ ] Reproducible resource benchmark (size, RAM, latency)

## Phase 1 — first real specialist models
- [ ] Motion feature extractor and camera-movement model
- [ ] Image quality/composition specialist
- [ ] Video scene/shot understanding specialist
- [ ] Audio event/speech utility models

Each modality requires explicit approval of a rights-cleared dataset before real-media training. The three already-approved Northstar editorial documents authorize text-only internal experiments and are not permission to train on external images, video, or audio.

## Phase 2 — compact multimodel runtime
- [ ] Model registry with versioned manifests and hashes
- [ ] Quantized formats and device-aware model selection
- [ ] Rust-first local inference runner
- [ ] Android-compatible packaging and offline tests
- [ ] Shared task router for MediaOS

## Phase 3 — original generative models
- [ ] Small image generation research
- [ ] Lightweight audio generation research
- [ ] Procedural + learned motion/video generation
- [ ] Evaluate quality against honest baselines

Large photorealistic video generation is not a near-term promise under strict CPU-only constraints. The initial objective is useful local specialist intelligence and deterministic/learned creative motion, then progressively more capable generation.
