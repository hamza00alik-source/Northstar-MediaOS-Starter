# Northstar CPU-only media engine

## Decision
Northstar production is GPU-free by design. The core production path must not require CUDA, a GPU runtime, Kaggle accelerators, NVENC, paid compute, or a hosted video-generation API. The CogVideoX/Kaggle experiment is retired from the active workflow.

## Honest capability boundary
Open-weight neural video generators commonly require substantial accelerator memory. The official LTX-Video repository documents CUDA-based local inference (with Apple MPS support on tested macOS hardware); contemporary model comparisons likewise show large model weights and GPU-memory requirements. A CPU-only deployment of these large diffusion/transformer models is not a credible baseline for reliable production.

Northstar instead implements a deterministic CPU motion-graphics engine:
- Original raster artwork plates generated in Rust from deterministic colour, texture and geometric procedures.
- Per-scene Ken Burns zoom movement and titles.
- H.264 software encoding through FFmpeg libx264.
- Deterministic concatenation into a single MP4.
- No GPU detection, CUDA libraries, remote inference, external provider or network access in the renderer.

This is original procedural artwork and animated motion graphics. It is not neural text-to-video, photorealistic generated footage, or documentary footage. Human review remains required.

## Rust implementation
The Rust core modules provide:\n- `cpu_media.rs`: `CpuVideoRequest` and `CpuScene` validation, deterministic PPM artwork generation, and `render_cpu_video` using FFmpeg software libx264.\n- `cpu_worker.rs`: durable queue task type `production.cpu_render`, idempotent enqueue, type-filtered claiming, safe relative output paths, FFprobe duration validation, SHA-256, offline eSpeak NG narration, and embedded MP4 scene captions (`mov_text`).\n- `queue.rs`: `claim_type` ensures the CPU worker never steals Agnes, storyboard, or unrelated tasks.\n\nThe worker only claims `production.cpu_render` tasks. Output assets are recorded as pending, publication/training rights remain false, and the worker makes no provider calls.

Run the direct renderer sample from the Rust crate directory with `cargo run --release --example cpu_sample -- ./northstar-pink-salt-cpu.mp4`. To exercise the durable SQLite queue end-to-end, run `cargo run --release --example cpu_queue_sample -- ./northstar-output`. The queue example creates a SQLite work queue, idempotently enqueues a 12-second pink-salt sample, claims only the CPU-render task type, generates offline English narration with eSpeak NG, embeds scene captions, renders MP4, probes audio/video/subtitle streams, hashes the output, and leaves all rights pending. FFmpeg with libx264, FFprobe and eSpeak NG must be installed. eSpeak NG is a basic offline synthetic voice; a higher-quality licensed voice model can be evaluated later, still without requiring a GPU.\n\nThis Rust worker is now connected to the Rust durable queue. It is not yet wired into the legacy Python API/dashboard or its existing approval UI; that cross-runtime migration remains separate and must preserve the existing review gates.

## Operating constraints
- No GPU use or GPU rental.
- No Kaggle notebook submission or accelerator workflow.
- No Agnes or other hosted generation calls.
- FFmpeg and libx264 must be installed locally.
- CPU render time depends on resolution, duration and CPU cores.
- Completed MP4s remain pending human creative and rights review; generation grants no publication or model-training rights.
