# Northstar — MediaOS + Research Lab

**Language decision (2026-12-02): Northstar is migrating to a Rust-first, ultimately Python-free application runtime.** The existing Python v1.8.0 implementation remains the legacy baseline until every capability is ported and verified. See [docs/RUST_MIGRATION.md](docs/RUST_MIGRATION.md) and [rust/README.md](rust/README.md). The first dependency-free Rust domain crate and Rust CI workflow are now present; this is a migration foundation, not yet a complete runtime replacement.

**Northstar is an internal working name only; public brand clearance is pending.**

An independent AI-native media and technology venture with two separated divisions: Studios (commercial media production) and Research (model evaluation, dataset governance, fine-tuning experiments and future proprietary model development).

MediaOS uses replaceable model providers and does not claim to own a video foundation model. Hosted inference, GPU execution, publishing, contracts and external commitments are not part of the active production path; external commitments require explicit approval.

## System-first architecture

Northstar is being built as a runtime-independent production and research system. Android app, server, hosting and deployment choices are deliberately deferred until the core system is complete. See [docs/SYSTEM_FIRST_ARCHITECTURE.md](docs/SYSTEM_FIRST_ARCHITECTURE.md) for system boundaries, lifecycle, completion criteria and implementation order. The seven outstanding completion areas, verified foundations, and evidence gates are tracked in [docs/NORTHSTAR_SEVEN_COMPLETION_PLAN.md](docs/NORTHSTAR_SEVEN_COMPLETION_PLAN.md).

## Current milestone — v1.8.0 (interruption recovery)
Northstar now recovers interrupted local FFmpeg renders from their deterministic output path. If a process stops after the MP4 is written or the asset is saved, the next execution validates the existing file, verifies its digest, and finalizes the run without rerendering or duplicating the asset. Ambiguous, missing or changed artifacts fail closed for operator review. `GET /recovery/report` provides a read-only reconciliation report across runs, queue tasks, local video files and persisted provider task IDs; it never starts work or contacts a provider. This is layered on v1.7's fenced lease heartbeats and durable SQLite queue. Recovered videos remain pending for human review; publication and training rights stay disabled. No always-on worker or external provider is enabled. See [docs/INTERRUPTED_PRODUCTION_RECOVERY.md](docs/INTERRUPTED_PRODUCTION_RECOVERY.md) and [docs/DURABLE_WORK_QUEUE.md](docs/DURABLE_WORK_QUEUE.md).

## Previous milestone — v1.5.1 (Agnes integration baseline)
MediaOS now supports two gated Agnes video paths: per-scene AI clips with persisted task tracking and FFmpeg assembly, or a manuscript workflow that submits the approved Northstar script for AI scenes, TTS narration and subtitles. A local background poller can complete tasks without repeated manual polling. All provider and TTS calls remain disabled until separate service terms, commercial rights and explicit approval are confirmed. Completed videos are probed with FFprobe, and video rights approval is blocked unless technical QA passes. See docs/AGNES_INTEGRATION.md and docs/PRODUCTION_VERIFICATION.md.

## ComfyUI execution bridge (read-only phase)
MediaOS exposes `GET /execution/comfyui/status` and a mobile dashboard status indicator. It is loopback-only, disabled by default, and only performs GET requests to `/system_stats` and `/queue`. It does not submit workflows, execute custom nodes, download weights or start inference. A specific vetted workflow template and model checkpoint are required before generation can be implemented.

## Model registry and benchmark API
The read-only model catalogue is available at `GET /models` and `GET /models/{model_id}`. `POST /models/{model_id}/eligibility-check` is a dry-run fail-closed policy check and never starts inference. Create and list persistent benchmark records at `POST /benchmarks` and `GET /benchmarks`; score records at `POST /benchmarks/{id}/score` with a SHA-256 digest of the output. The API records the supplied digest but does not verify the file bytes; `output_evidence_verified` therefore remains false. Benchmark records calculate a weighted score (1–5) and a quality screen from the fixed rubric. The screen is only a triage aid; it cannot grant publication or training rights. Supplied output hashes are recorded but not independently verified. No model execution is wired to these endpoints.

## CPU-only production path

Northstar production is GPU-free by design. The Rust core includes a deterministic CPU artwork and FFmpeg/libx264 motion-graphics renderer; it requires no CUDA, GPU, Kaggle accelerator or hosted generation provider. It creates original procedural crystal visuals and animated scenes, with optional offline eSpeak NG narration and embedded captions, not neural text-to-video footage. See [docs/CPU_ONLY_MEDIA_ENGINE.md](docs/CPU_ONLY_MEDIA_ENGINE.md) and the [verified 24-second sample report](docs/CPU_SAMPLE_VERIFICATION.md). The [CPU-only sample workflow](.github/workflows/cpu-video-sample.yml) renders and validates a real MP4 on a standard CPU runner, then uploads it as a downloadable workflow artifact.

## Open model evaluation

See [`docs/MODEL_EVALUATION.md`](docs/MODEL_EVALUATION.md) for the current open-weight model register, model-vs-code license distinctions, hardware requirements, territory restrictions, zero-cost feasibility assessment and the common Himalayan pink salt benchmark. Desk research only: no new model has been downloaded or run, and no additional provider is enabled. The machine-readable, fail-closed candidate list is [`research/model_registry.json`](research/model_registry.json); all model and execution-engine entries remain disabled.

## Independent generation engine (research milestone)

The Rust core defines a provider-independent generation contract and a working CPU-only procedural motion-graphics engine connected to its durable SQLite queue. GPU-based CogVideoX workers, Kaggle notebooks and GPU workflows have been retired from the repository. Northstar does not claim neural text-to-video generation; see [docs/CPU_ONLY_MEDIA_ENGINE.md](docs/CPU_ONLY_MEDIA_ENGINE.md).

## Video-first production engine

The scene-clip assembler now normalizes mixed source clips into a consistent portrait MP4 timeline (1080x1920, 30 fps by default), with configurable contain/cover framing and subtitle burn-in. This is a media-editing improvement, not a video-generation model. See [docs/VIDEO_ENGINE.md](docs/VIDEO_ENGINE.md) for the current pipeline, verification boundaries and next milestones.

## First Studios sample

The first Khewra pink rock salt video has a fact-checked pre-production brief at [`docs/FIRST_PINK_SALT_VIDEO_BRIEF.md`](docs/FIRST_PINK_SALT_VIDEO_BRIEF.md). It is not yet generated media; the Agnes external-generation and rights gates remain closed.

## Production verification
A local simulated HTTP contract test now exercises the real Agnes adapter through manuscript submission, task polling, MP4-shaped download, asset registration, idempotent polling and the human rights gate. It does not contact Agnes or generate real media. See [`docs/PRODUCTION_VERIFICATION.md`](docs/PRODUCTION_VERIFICATION.md) for the evidence boundary and real-production acceptance checklist. The first genuine AI video still requires an explicitly authorized, terms-reviewed provider run and human output inspection.

## Production orchestration
POST /orchestration/runs creates one local story draft, production job and visual prompt plan. Runs pause for human story approval. Advancing local stages does not call a provider. Read and advance runs through the orchestration endpoints.

## Asset quality and visual triage
- Images are decoded and checked for PNG/JPEG/WebP format, single-frame still image, dimensions (256–8192 px per side) and a 25 MB size cap.
- SHA-256, byte size, dimensions and shot number are persisted.
- Visual inspection flags near-uniform/low-contrast images, very low detail, almost-black/bright images, extreme aspect ratios and very few detected edges.
- Flags are triage hints only. They do not prove aesthetic quality, factual accuracy, correct product identity or publishability.
- Scene generation can resume by passing shot numbers already completed and persisted. Verify existing files and checksums before passing them. Provider retries remain disabled.
- Technical QA, visual triage, rights review and human creative approval remain separate.

## Local setup
Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn mediaos.api:app --reload
```

Open http://127.0.0.1:8000/dashboard or http://127.0.0.1:8000/docs. Run tests with pytest. Database defaults to mediaos.db; set MEDIAOS_DB_PATH for another local path.

## Proprietary model research

Northstar Research now includes StoryScore, a small supervised editorial model,
and Northstar Mind v0.1, a byte-level causal Transformer trained from random
initialization. Mind has a CPU-only training script and an optional PyTorch extra.
It is not yet a useful general-purpose language model: a rights-cleared corpus,
training run, held-out evaluation and human quality review are still required.
See `research/NORTHSTAR_MIND.md`. No paid compute or external model service is enabled.

## Provider safety
The Cloudflare FLUX.1 schnell image adapter and Agnes video adapter are blocked by default. Agnes must run separately on loopback; MediaOS does not store its API key. The Agnes adapter is connected to persisted multi-scene and manuscript workflows, task polling, downloads, background recovery and final video delivery. Manuscript mode requests Agnes-generated narration and subtitles; silent clip mode burns Northstar script captions into the MP4. No provider credentials or live generation are configured. No external provider requests or paid services are enabled.

## Limitations and security
The story engine is template-based, not a trained language model. Visual inspection uses basic image statistics, not a vision-language model. It cannot reliably detect wrong products, hallucinated scenes, text artifacts, brand misuse, factual errors or aesthetic problems. Human visual and rights review remain mandatory. The local still-image renderer creates motion graphics, not genuine AI-generated video. The Agnes route can assemble genuine AI-generated clips when a separately running Agnes service is explicitly enabled. Live video, voice and subtitle quality have not been verified. TTS requires its own terms and commercial-rights gate; no publication is automatic.

The API has no authentication and must only be run in a trusted local environment; do not expose it to the public internet.

## Durable work queue

A host-independent SQLite queue supports idempotent enqueue, transactional claims, fenced leases, active lease renewal for long tasks, bounded retries, crash recovery and audited task transitions. The explicitly invoked worker executes registered local handlers only; no always-on service or provider generation is enabled. See [docs/DURABLE_WORK_QUEUE.md](docs/DURABLE_WORK_QUEUE.md).

