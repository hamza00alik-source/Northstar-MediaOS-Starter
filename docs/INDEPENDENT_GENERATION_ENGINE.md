# Independent generation engine — CPU-only direction

## Decision (2026-12-02)

Northstar's active production path is GPU-free. The previous CogVideoX-2B CUDA worker, supervisor, Kaggle notebook, Kaggle workflow and GPU setup guide have been retired. Do not restore or invoke them as part of Northstar production.

## What is implemented

The Rust crate provides:
- Versioned generation request/receipt and fail-closed execution policy contracts.
- A procedural CPU visual plate renderer and FFmpeg/libx264 software video encoder.
- A durable SQLite queue task type, `production.cpu_render`, with idempotent enqueue and task-type-isolated claiming.
- Output-path confinement, no-overwrite behavior, FFprobe duration validation and SHA-256 receipts.
- Publication and model-training rights default to false; output remains pending human review.

See [CPU_ONLY_MEDIA_ENGINE.md](CPU_ONLY_MEDIA_ENGINE.md) for the implementation and runnable examples.

## Capability boundary

The CPU renderer produces original procedural artwork and animated motion graphics. It is not a neural text-to-video model and does not synthesize photorealistic physical motion. Neural video models currently considered unsuitable for Northstar's no-GPU requirement are not part of the production runtime.

## Operating policy

- No GPU, CUDA, NVENC, GPU rentals or accelerator workflows.
- No Kaggle notebook submission.
- No hosted generation provider is called by the CPU worker.
- No automatic publishing.
- Every output remains pending human creative, factual and rights review.
- Publication rights and training rights are separate and remain disabled unless separately reviewed and approved.

