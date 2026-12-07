# Northstar Mobile-First Offline AI Architecture

Status: active implementation blueprint for branch `mobile-first-offline-ai`.
Policy: no cloud AI inference, no external generative-AI APIs, no paid AI services,
and no silent remote inference fallback. Internet is allowed for model distribution,
trend research, official social-platform APIs, account authorization and app updates.

## 1. Product decision

Northstar is a native Android media-production studio backed by a Rust-first
local engine. It is not a Cloudflare page, hosted dashboard, or thin API client.
The phone is a first-class compute target. Windows support will reuse the same
project format, model manifests, Rust domain logic, and training dataset format.

The app must detect the actual device instead of assuming that all phones have
the same CPU, GPU, NPU, memory, thermal envelope, or supported operators. Model
routing is capability-based: NPU where a supported delegate exists, then GPU,
then CPU. A failed accelerator preflight must not silently route work to a
server.

## 2. Android compute strategy

Use the phone's whole SoC, not only its CPU:

- CPU: orchestration, tokenizer work, lightweight models, data preparation,
  encoding, evaluation and fallback inference.
- GPU: supported neural-network operators, image generation and selected
  video/frame operations.
- NPU/AI accelerator: supported quantized inference through vendor/runtime
  delegates. NPU availability is vendor-specific; Android does not provide one
  universal API that guarantees every model runs on every NPU.
- ISP/media codecs: image decode/encode and hardware video decode/encode.
- RAM/storage/thermal telemetry: preflight model loading and training batches,
  throttle long tasks, pause when thermal pressure rises.

Runtime choices are per model, not one universal runtime:

| Workload | Preferred local runtime | Fallback |
|---|---|---|
| Small text LLM | llama.cpp / GGUF on ARM64 | CPU-only llama.cpp |
| Vision, image and compact neural nets | LiteRT CompiledModel | LiteRT CPU |
| Custom PyTorch-exported specialist models | ExecuTorch | XNNPACK CPU |
| Northstar domain logic and dataset control | Rust `northstar-core` | None |
| Media decode, encode, mux and render | Android MediaCodec + FFmpeg where needed | Software codec |

Official implementation references:
- LiteRT Android CPU/GPU/NPU: https://developer.android.com/ai/custom
- LiteRT NPU delegate and fallback: https://developers.google.com/edge/litert/next/npu
- ExecuTorch Android and Vulkan: https://docs.pytorch.org/executorch/stable/getting-started.html
- llama.cpp Android ARM64 / OpenCL: https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md

## 3. Model strategy: small specialists, not one giant assistant

Northstar should maintain six initial specialist families and two later
families. Multiple roles can share a compact model package; model count is not
the same as number of capabilities.

| Family | Initial candidate / direction | Northstar role | Target package size |
|---|---|---|---|
| Language + planning | Qwen3.5-0.8B or Qwen3-0.6B quantized | Briefs, scripts, story structure, shot prompts, production agent | 0.5–1.0B parameters |
| Vision + QC | Qwen3.5-0.8B multimodal or a compact vision encoder | Reference understanding, frame inspection, product/character checks | 0.1–0.8B |
| Image generation/editing | DreamLite 0.39B as a research candidate; build Northstar adapters | Product images, keyframes, posters, image edits | 0.2–0.6B student |
| Video generation | Wan2.1 VACE 1.3B only as a teacher/reference candidate; build a smaller Northstar temporal student | Short image-to-video, motion and scene generation | 0.1–0.5B student target |
| Speech recognition | Whisper tiny or Moonshine tiny | Transcription, subtitles, voice commands and timing | 30–100M |
| Text-to-speech | Kokoro-82M LiteRT bundle | Narration and character dialogue | 30–100M |
| Motion | MediaPipe pose / compact temporal motion model | Pose extraction, motion transfer and continuity signals | 10–100M |
| Music / sound | Add only after an offline, commercially usable compact model passes review | Music beds, ambience and sound effects | 50–300M |

### Model selection notes

- Qwen3.5-0.8B is the first compact language/vision candidate to test. It
  should not be assumed to be the best for every prompt until benchmarked on
  Northstar scripts and reference images.
- DreamLite is a promising 0.39B unified image generation/editing research
  candidate. Its authors report on-device operation, but Northstar must verify
  the exact checkpoint license, Android runtime conversion, device memory and
  output quality before enabling it:
  https://github.com/ByteVisionLab/DreamLite
- Wan2.1 VACE-1.3B is not designated as a phone runtime. It is a useful
  reference/teacher candidate for character-conditioned video research.
  The official Wan repository lists a 1.3B video family but documents a
  PyTorch workflow; Android execution is not established:
  https://github.com/Wan-Video/Wan2.1
- Kokoro-82M has an official LiteRT-LM package for on-device use. Its listed
  locales include English, Spanish, French, Italian, Portuguese, Hindi,
  Mandarin and Japanese; Urdu is not listed. Do not promise Urdu narration
  until a separate voice is tested and licensed:
  https://developers.google.com/edge/mediapipe/solutions/audio/text_to_speech
- Whisper tiny is a practical offline speech-recognition baseline. Compare it
  with Moonshine tiny on target accents and languages before choosing a default.

All model candidates remain disabled until exact model-card, tokenizer,
preprocessor, VAE, voice and auxiliary-component licenses are checked. The
source-code license and model-weight license are separate. A research candidate
is not an installed or verified runtime.

## 4. Actual media-company workflow

One local production graph should cover:

1. Brief intake and product/brand facts.
2. Research notes and claim/source tracking.
3. Script and storyboard generation.
4. Character bible, reference images, wardrobe and location continuity.
5. Image/keyframe generation.
6. Short video and motion generation.
7. Narration, dialogue, music and sound effects.
8. Timeline assembly, captions, transitions, color/audio normalization.
9. Technical QA, visual QA, audio QA and continuity scoring.
10. Human creative approval, rights review and local export.

The Rust production engine remains the source of truth for projects, jobs,
assets, timeline, queue, hashes, provenance and recovery. The Android UI is a
native controller/editor, not a separate competing database.

## 5. Learn from real production results from day one

Northstar records each real local AI result immediately:

- task/modality, project and source-group IDs;
- exact model ID, model revision and runtime;
- prompt, settings and input/reference fingerprints;
- output path, output SHA-256 and technical metadata;
- model/data/voice license identifiers and training-rights status;
- independent evaluator scores and human rating/correction;
- dataset split and training-run lineage.

The Android app's local SQLite learning store captures result metadata. The Rust
core's new `dataset` module stores multimodal examples and builds
source-disjoint train/validation/test snapshots. Both require explicit training
rights, human review and a minimum quality score before an example can enter a
training snapshot.

### Why generated outputs are not automatically ground truth

An AI can produce a wrong product, inconsistent character, broken motion,
hallucinated fact or poor narration. Automatically training on every output
would reinforce errors and cause model collapse. Northstar therefore captures
all results but only promotes reviewed, rights-cleared examples into training.

### Day-one learning loop

1. Generate media locally with a selected model.
2. Capture the result and its provenance automatically.
3. Run independent technical and model-based quality checks.
4. Record user rating and corrections.
5. Mark training rights separately from publication rights.
6. Add only eligible samples to a modality-specific dataset.
7. Keep all samples from the same source/project group in one data split.
8. Train a small adapter, ranker or student model when enough examples exist.
9. Compare against a frozen baseline on untouched validation/test sets.
10. Promote only if the candidate improves; retain rollback checkpoints.

The first days may collect data without changing generative weights. This is
correct: the trainer must wait for enough high-quality examples, not manufacture
a false improvement from a handful of outputs.

## 6. On-device training policy

- Training is category-specific; text, image, video, speech and motion do not
  share one generic trainer.
- Start with small trainable heads, ranking models and adapters. Use LoRA or
  other parameter-efficient fine-tuning only when the model architecture and
  runtime support it.
- Distill from a pretrained teacher only when its license permits the intended
  training use and its outputs have been reviewed.
- Do not assume a model's outputs may be used to train another model.
- Training runs are resumable, checkpointed, reproducible and evaluated against
  a frozen baseline.
- Run in bounded batches. Pause on thermal throttling, low battery, low free
  storage or memory pressure. Prefer charging/idle periods for longer jobs.
- A model update is not promoted solely because training loss decreases.

The first native implementation now includes a local model importer, device profile,
SQLite feedback capture, rights-aware dataset builder, Rust multimodal dataset
store, LiteRT-LM text inference, automatic NPU→GPU→CPU fallback, and a small
on-device text preference ranker. Rating a real output or granting training rights
automatically triggers a bounded learning attempt.
The ranker learns from reviewed, rights-cleared production outputs and is promoted
only when it beats a held-out majority baseline. The app captures all text outputs
from the first generation; training waits until enough independent project groups
and both positive and negative ratings exist. It ranks text quality; it does
not update Qwen's generative weights. Image/video/audio generative trainers and
accelerator-specific training kernels remain subsequent implementation slices.

## 7. APK and security boundaries

- Native Kotlin + Jetpack Compose application.
- Rust core is packaged as an Android ARM64 JNI shared library; initial JNI
  calls expose core version and mobile-routing module availability. Full project,
  timeline and dataset operations are still being connected.
- Model packages can be imported locally or downloaded over HTTPS from a versioned catalogue.
- Downloads use Android DownloadManager, default to unmetered Wi-Fi, and are installed only after catalogue size-range and SHA-256 verification.
- Model files are stored in app-private storage; the catalogue includes format, source, license, runtime, minimum API/RAM/storage and checksum.
- SQLite remains local and authoritative for projects, model inventory, learning records and trend cache.
- INTERNET and ACCESS_NETWORK_STATE permissions support distribution and online integrations; cleartext HTTP remains disabled.
- No hosted LLM, remote model execution or cloud AI inference adapter is part of the mobile application.
- Trend research and platform publishing use public feeds and official platform APIs, not AI inference services.

## 8. Implementation sequence

1. **Mobile foundation:** native APK project, secure internet boundary, local model import, device profile and learning capture.
2. **Model distribution:** versioned catalogue, compatibility preflight, Wi-Fi-only background downloads, integrity verification and updates.
3. **Rust bridge:** package `northstar-core` for Android ARM64 through JNI;
   move the existing project, timeline, queue and dataset stores into the APK.
4. **Text runtime:** benchmark the integrated Qwen3-0.6B LiteRT-LM package on
   the target handset; improve script, shot-planning and tool-use workflows.
5. **Vision runtime:** integrate frame/reference inspection and multimodal QC.
6. **Image runtime:** integrate a compact image generator and editing pipeline.
7. **Speech runtime:** integrate offline ASR and Kokoro/Piper-compatible TTS.
8. **Video runtime:** implement a device-adaptive short-clip pipeline; start
   with keyframe animation, motion/temporal modules and distilled small models.
9. **Training workers:** category-specific on-device trainers, snapshot gates,
   checkpoints, evaluation, promotion and rollback.
10. **Complete Studio:** multi-shot editor, continuity tools, audio mixer,
   subtitles, render/export and project templates.
11. **Windows:** reuse Rust core, model registry, dataset format and project
    interchange.

## 9. Current implementation truth

Already present in the repository:
- Rust domain, queue, production, story, timeline/long-form, media probe,
  procedural CPU renderer, model registry, MiniLab prototype and learning core.
- Python legacy control plane and local FFmpeg assembly.
- Long-form timeline/continuity work on the existing feature branch.
- Existing CI evidence for Python, Rust core and CPU MiniLab on the long-form
  branch head.

Added on `mobile-first-offline-ai`:
- Native Android Gradle/Compose project foundation.
- No-INTERNET manifest and optional GPU native-library declarations.
- Local model file import with SHA-256.
- Local project database and device profile.
- AndroidX Media3 Transformer for offline image/video sequence assembly, optional background audio, hardware codec export and local MP4 delivery.
- LiteRT-LM local text inference with automatic NPU→GPU→CPU fallback and manual accelerator selection.
- SQLite result capture, human rating, training-rights review and JSONL splits.
- Local external dataset import for text/image/video/audio/motion with source/license manifest and SHA-256 provenance.
- On-device text preference ranker with automatic training attempts after real-output review and rights approval.
- Rights-aware multimodal dataset store and mobile compute router in Rust.

Not yet complete or verified:
- Android APK build and artifact publication are still being verified by CI; handset installation and performance are not yet verified.
- Expanded JNI calls for native production/timeline integration.
- Vision, image, audio or neural video inference in the APK.
- Rich multi-track timeline editing, transitions, captions, color/audio mixing and render queue UI; current Media3 slice is a first local assembly/export path.
- Neural video generation on the user's exact phone.
- Category-specific neural fine-tuning on Android.

Do not label any unverified capability as complete.


### Online model distribution and trends
The first catalogue contains the verified 614 MB Qwen3-0.6B LiteRT-LM INT8 artifact. The Android downloader is Wi-Fi-only by default, checks device API/ABI/RAM/storage before enqueueing, and verifies the catalogue size range and exact SHA-256 before registering it. This is a starter pack, not a claim that every phone can run every model. Additional packs must be separately tested, licensed and added with immutable checksums.

Trend discovery uses the Google Trends public RSS feed by country code and caches the timestamped snapshot locally. Offline mode can read cached trends but cannot discover new ones. Publishing integrations must use each platform's official APIs and user-authorized account tokens; direct posting is not complete until each provider adapter and authorization flow is implemented and tested.
