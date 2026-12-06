# Northstar Mobile Model Evaluation Register

Snapshot: 2026-12-06. This register is a shortlist for a native Android,
offline-first media studio. It is not a claim that any candidate is installed,
tested on the user's handset, or approved for commercial use.

## Selection principles

1. Prefer compact specialist models and shared small multimodal models.
2. Prefer Apache-2.0 or MIT checkpoints where practical, but review every
   checkpoint, tokenizer, VAE, preprocessor, voice and auxiliary component.
3. Evaluate CPU, GPU and NPU paths separately on real target devices.
4. A GitHub source-code license is not the model-weight license.
5. No hosted inference, paid API, cloud GPU or automatic remote fallback.
6. Model files are imported locally and verified by SHA-256.
7. Every model starts disabled until the exact checkpoint and runtime pass QA.

## Initial mobile shortlist

| Capability | Candidate | Northstar decision | Important caveat |
|---|---|---|---|
| Language / production assistant | Qwen3-0.6B LiteRT-LM | **First Android inference integration** | Google AI Edge lists a 0.6 GB `.litertlm` package for CPU/GPU. Import locally; test speed, memory and script quality on the handset. |
| Multimodal language + vision | Qwen3.5-0.8B | Next compact multimodal candidate | Verify exact checkpoint, tokenizer, vision encoder, runtime export and memory. |
| Text-only fallback | Qwen3-0.6B | Lightweight language baseline | Less capable than larger models; benchmark story/script quality. |
| Image generation/editing | DreamLite 0.39B | Research candidate | Upstream reports on-device performance; verify exact weights license and Android execution. |
| Image-to-video | MobileI2V 0.27B | Highest-priority mobile research candidate | Upstream reports a mobile demo, but the published inference path uses CUDA/PyTorch and depends on a video VAE plus Qwen2-0.5B; Android ARM64 runtime, exact weights license and target-device performance remain unverified. |
| Video generation / reference | Wan2.1 VACE-1.3B | Teacher/reference candidate | Not designated as an Android runtime. Use to research/distill smaller Northstar temporal models only if rights permit. |
| Speech recognition | Whisper tiny | Offline ASR baseline | Measure target languages, accents and subtitle timing. |
| Text-to-speech | Kokoro-82M LiteRT-LM | First Android TTS candidate | Listed locales include English, Spanish, French, Italian, Portuguese, Hindi, Mandarin and Japanese; Urdu is not listed. |
| Motion analysis | MediaPipe Pose Landmarker | Compact pose/continuity component | Motion analysis, not a generative motion model. |
| Embeddings | gte-small or a compact equivalent | Later local search component | Validate embedding quality on Northstar's asset and script retrieval tasks. |

## Runtime strategy

- **llama.cpp:** small quantized text models on Android ARM64; use CPU first and
  test compatible GPU backends where the SoC supports them.
- **LiteRT:** image, audio and compact neural models; use CPU/GPU/NPU delegates
  only when supported and benchmarked.
- **ExecuTorch:** custom exported PyTorch specialist models; use XNNPACK or
  Vulkan when supported.
- **Rust:** model registry, hardware-aware routing, production orchestration,
  dataset governance, training job control and evaluation.
- **Android MediaCodec / FFmpeg:** decode, encode, mux, subtitles and final
  timeline rendering.

Official runtime documentation:
- https://developer.android.com/ai/custom
- https://developers.google.com/edge/litert/next/npu
- https://docs.pytorch.org/executorch/stable/getting-started.html
- https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md

## Video strategy

No currently selected video checkpoint is approved for Android generation.
MobileI2V 0.27B is the first image-to-video candidate to preflight because its
upstream project reports a mobile demo, but the released inference instructions
still show a CUDA/PyTorch path and auxiliary VAE/text-encoder dependencies. It
must pass the Android port, license, RAM, thermal and output-quality gates in
[the MobileI2V Android preflight](MOBILEI2V_ANDROID_PREFLIGHT.md) before any
APK integration. Wan2.1 VACE-1.3B remains a research teacher/reference candidate,
not the mobile default. Northstar's own video family should start with compact temporal
modules: keyframe conditioning, motion/pose extraction, frame interpolation,
short latent clips and temporal consistency. A small student target is
0.1–0.5B parameters, but this is a research target, not a guaranteed quality or
performance claim. Build quality progressively from 1–3 second low-resolution
clips before attempting long-form generation.

## Learning and fine-tuning

Northstar captures real output receipts from day one. Every receipt includes
model revision, prompt, input/output hashes, source group, output path, license,
training-rights status, technical checks and human feedback.

Only examples with explicit training rights, human review and a high quality
score enter the modality-specific training snapshot. Same-project samples stay
in the same train/validation/test split. A model's outputs are not automatically
ground truth; unfiltered self-training would amplify errors. Fine-tune adapters
or distill compact students only when model licenses permit it and a held-out
benchmark demonstrates improvement.

## Excluded from the active product

- Agnes hosted generation and all Agnes adapters.
- Cloudflare Workers AI image generation.
- Any remote model API or hosted inference.
- HunyuanVideo-1.5 as a training teacher: its reviewed license restrictions
  conflict with Northstar's cross-territory and model-improvement plans.
- Large 5B–30B+ video models as default Android targets.

## Status

All registry candidates remain disabled by default. The Android app currently
supports local model-file import and SHA-256 registration; actual inference
adapters and on-device neural trainers are not yet wired into the APK.
