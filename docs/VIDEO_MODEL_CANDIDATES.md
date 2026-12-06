# Northstar mobile model candidates

Snapshot: 2026-12-06. This is the compact, offline-first shortlist. No candidate
is automatically downloaded or enabled. Model files are imported locally and
must pass exact checkpoint, component-license and handset-runtime review.

## First local text model

**Qwen3-0.6B LiteRT-LM** is the first Android text-inference integration.
Google's LiteRT-LM documentation lists a 0.6 GB Qwen3-0.6B package for local
CPU/GPU inference. Northstar's app supports local .litertlm import and CPU/GPU/
NPU backend selection. Actual speed, RAM use and quality still need testing on
the target phone.

Official model package: https://huggingface.co/litert-community/Qwen3-0.6B
Runtime API: https://github.com/google-ai-edge/LiteRT-LM

## Compact specialist shortlist

| Category | Candidate | Role | Status |
|---|---|---|---|
| Language | Qwen3-0.6B LiteRT-LM | Scripts, plans, briefs and shot lists | First runtime integrated in APK source |
| Multimodal understanding | Qwen3.5-0.8B | Text + image understanding | Next runtime candidate |
| Image generation/editing | DreamLite 0.39B | Product images, keyframes and image edits | Research candidate; exact weights license and Android execution must be verified |
| Video generation | Wan2.1 VACE-1.3B | Teacher/reference for motion-conditioned video research | Not designated as a phone runtime |
| Northstar video student | 0.1–0.5B target | Short, low-resolution image-to-video and motion-conditioned clips | Original model not trained yet |
| Speech recognition | Whisper tiny | Offline transcription and subtitles | Candidate |
| Text-to-speech | Kokoro-82M LiteRT-LM | Narration | Candidate; Urdu support not assumed |
| Motion | MediaPipe Pose Landmarker | Pose extraction and continuity signals | Candidate / compact component |
| Embeddings | GTE-small 33M | Local semantic search | Later optional component |

## Video strategy

Wan2.1 VACE-1.3B is a reference/teacher candidate, not an assumption that the
phone can run it. Build a small Northstar temporal model with an incremental
capability ladder:

1. Pose and motion extraction.
2. Frame interpolation and temporal consistency.
3. Keyframe-conditioned animation.
4. Short low-resolution image-to-video.
5. Text-conditioned clips after the earlier stages are stable.
6. Longer multi-shot video after continuity and memory budgets are measured.

The first Northstar student target is 0.1–0.5B parameters. This is an
engineering target, not a guarantee of high-quality photorealistic video on
every phone. Train or distill only from data and teacher outputs whose exact
licenses permit that use.

## Runtime mapping

- Text: LiteRT-LM for the first Android integration; llama.cpp/GGUF remains an
  alternative if model conversion or device support requires it.
- Vision/image/audio compact models: LiteRT CPU/GPU/NPU where supported.
- Custom specialist models: ExecuTorch or LiteRT, selected per model.
- Motion: MediaPipe and small temporal networks.
- Timeline and orchestration: Rust.
- Media encode/decode: Android MediaCodec and FFmpeg where appropriate.

Official runtime documentation:
- https://developer.android.com/ai/custom
- https://github.com/google-ai-edge/LiteRT-LM
- https://docs.pytorch.org/executorch/stable/getting-started.html
- https://github.com/ggml-org/llama.cpp

## Training from actual Northstar work

Every local generation is captured with its model revision, prompt, input/output
hashes, source group, output path, feedback and rights state. The user can rate
outputs and separately confirm training rights. Positive reviewed examples
become supervised data; negative reviewed examples remain available for
preference learning. Source groups are kept disjoint across splits.

The first learned Northstar model is a small text preference/quality ranker.
It does not change Qwen's generative weights. Category-specific image, video,
audio and motion trainers must be implemented and validated separately.

## Non-negotiable exclusions

- No Agnes or Cloudflare generation adapters.
- No hosted inference, paid APIs or cloud GPU.
- No automatic model downloads.
- No assumption that publication permission implies training permission.
- No assumption that a model's outputs can be used to train another model.
- No large 5B–30B model as the default Android runtime.
