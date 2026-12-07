# Northstar Android MediaOS — implementation blueprint

**Decision date:** 2026-12-07  
**Product direction:** Android-first, internet-connected, on-device AI media company.  
**Hard constraints:** no paid AI APIs, no hosted/cloud inference, no GPU rental, CPU-first fallback, local training and local media processing. Use device GPU/NPU when present and supported, but never require it for the whole app.  
**Repository baseline inspected:** `main`; existing Python MediaOS v1.8.0, Rust core/MiniLab, SQLite queue, CPU FFmpeg renderer, model registry, benchmark and provenance safeguards. This document supersedes the earlier decision to defer the Android client; it does not authorize deleting working legacy functionality.

## 1. Product definition

Northstar is a complete media-company operating system, not just a video generator. The Android app owns the user experience and coordinates:

1. Company workspace: brands, clients, products, campaigns, calendars and goals.
2. Research desk: web trend discovery, competitor/public-interest research, source capture and fact checks.
3. Creative studio: briefs, concepts, scripts, storyboards, shot lists, images, video clips, narration, music/sound, editing and exports.
4. Publishing desk: platform-specific copy, captions, thumbnails, metadata, schedules, OAuth connections and publishing where platform APIs permit.
5. Analytics: import post metrics, compare campaign performance, produce reports and recommendations.
6. Model Center: model catalogue, compatibility checks, downloads, storage, licenses, runtime health and model updates.
7. MiniLab: dataset registry, feedback capture, local training/fine-tuning where supported, evaluation, quantization, checkpoint versioning and rollback.
8. Operations: resumable jobs, queues, logs, backups, audit trail and approvals.

A model is a component, not the company. The orchestrator, production workflow, asset store, publishing integrations and learning loop are equally essential.

## 2. Repository inventory and migration boundary

### Existing and reusable

- Python/FastAPI MediaOS v1.8.0: production records, SQLite persistence, campaign/story workflows, gated adapters, durable queue, lease fencing, interruption recovery, asset QA and dashboard contracts.
- Rust `northstar-core`: job lifecycle, rights decisions, queue, generation contracts/adapters, story/learning primitives, CPU media renderer/workers, shot pipeline/store/worker and initial MiniLab.
- Model registry and benchmark endpoints plus `research/model_registry.json`.
- Provenance and dataset safeguards: source separation, rights approval, split validation and SHA-256 checks.
- FFmpeg/FFprobe pipeline for assembly, normalization, subtitles, encoding and validation.
- Northstar Mind experimental byte-level language model and StoryScore research.

### Not yet demonstrated in inspected source

- A native Android Gradle application and signed APK pipeline.
- Integrated Android model runtime with real downloadable weights.
- Wan neural video inference integrated into the app.
- Complete image, audio and video understanding/generation runtimes.
- Cross-platform social OAuth/publishing adapters.
- End-to-end Android training/evaluation UI and production-grade small-model training.
- A general-purpose Northstar foundation model or a rights-cleared multimodal training corpus.

Do not claim these are complete until code, tests and device evidence exist. Do not delete Python until Rust parity tests cover the existing workflows and the Android app has a verified migration path.

## 3. Target architecture

```text
Android App (Kotlin + Jetpack Compose)
  ├── Company workspace / Studio / Research / Publishing / Analytics
  ├── Model Center + device capability and storage manager
  ├── Local-first database, asset library, encrypted secrets
  ├── Job scheduler, resumable queue, notifications
  └── Android platform adapters (share sheet, media store, OAuth, permissions)
          |
          | JNI / stable versioned contracts
          v
Rust Northstar Core
  ├── Orchestrator + workflow state machines
  ├── SQLite repositories + audit log
  ├── Model registry / policy / compatibility / download manager
  ├── MiniLab dataset / training / evaluation / packaging
  ├── Media pipeline + FFmpeg/FFprobe adapters
  └── Runtime adapters (per-model, per-device)
          |
          +--> Local model runtimes: CPU / GPU / NPU
          +--> Local files: model packs, datasets, assets, checkpoints
          +--> Internet: public research, model downloads, social APIs,
                        platform OAuth, app/model update manifests
```

The app must remain useful offline for local creation, editing, model inference and training. Internet is used for fresh information and platform actions, not remote AI inference. No Cloudflare-hosted web page is required as the product.

### Backend decision

**No cloud inference backend is required. No always-on Northstar cloud backend is required for the first Android release.** The phone can own the SQLite database, queue, inference, training and media files.

A backend may later be useful for secure OAuth token exchange/callbacks, shared team workspaces, push notifications, cross-device sync and scheduled jobs while the phone is off. Those are optional product services, not AI inference. Prefer direct OAuth PKCE and platform APIs where supported; never embed provider secrets in the APK. Publishing depends on each platform's API permissions, app review, scopes and rate limits. The app cannot promise unrestricted automatic posting to every social network.

## 4. Reuse Qwen and Wan correctly

There are four distinct things: (a) repository/source code, (b) architecture and algorithms, (c) pretrained weights/checkpoints, and (d) training data. They are not interchangeable.

- Reusing code gives us implementation, not learned model parameters.
- Reimplementing an architecture gives us a model structure, not learned capability.
- A pretrained checkpoint contains learned parameters. If the exact checkpoint license permits the intended use, we may download it into the app's model store and run/fine-tune it.
- Training data is not automatically included in a model repository. A model card may describe data or provide a partial dataset, but it does not imply access to the complete original corpus.
- Distillation/fine-tuning on permitted teacher outputs can create a smaller Northstar model, but it does not reproduce the teacher's complete capability or transfer rights automatically.
- Every dependency, codebase, checkpoint, tokenizer, VAE, encoder, voice and dataset needs its own license/provenance record.

**Do not copy the full Qwen/Wan repositories into the APK.** Keep source integrations and notices in the repository; download compatible model packs separately from official or verified sources. Store exact revision, SHA-256, license URL/text, model card, required runtime and hardware profile in the registry.

## 5. Model plan: 10 specialist families, not 10 giant models

The first production target is a catalogue of about **10 model families**, with only 2–3 small core packs offered at first install. Variants are selected by device tier; the phone should not download every variant.

| # | Family / capability | Initial candidate | Role and deployment rule |
|---|---|---|---|
| 1 | Language + agent planner | Qwen3.5-0.8B / 2B class, after exact checkpoint/runtime/license validation; evaluate Qwen4 small releases as they become available | Briefs, scripts, tool plans, copy, structured output. Quantized local LLM; choose by measured RAM and token speed. |
| 2 | Vision-language understanding | Small Qwen-VL family checkpoint or equivalent mobile VLM | Read product images, describe scenes, OCR/context and visual QA. Optional pack; not always resident. |
| 3 | Image generation/editing | Mobile-optimized SD 1.5 / SDXL-compatible or compact DiT checkpoint with tested Android backend | Thumbnails, backgrounds, product creatives. Do not default to 7B Qwen-Image on ordinary phones. |
| 4 | Image enhancement / segmentation | Lightweight segmentation, matting, upscaling and restoration models | Cut-outs, cleanup, masks, resize and product isolation. Several tiny task models may share one pack. |
| 5 | Video generation | MobileWan research checkpoint (Wan2.2-TI2V-5B-derived) only on verified supported Snapdragon/NPU tiers; otherwise compact video model or existing image-to-video/clip workflow | Genuine neural video. Experimental device-gated pack, not universal baseline. |
| 6 | Video understanding | Compact shot-boundary, scene classification, motion and keyframe models | Analyse uploaded/generated footage, shot selection, continuity and summaries. |
| 7 | Speech recognition | Whisper tiny/base or sherpa-onnx-compatible compact ASR | Transcription, subtitles, voice notes and timing. Benchmark Urdu and target languages. |
| 8 | Text-to-speech | Piper voice packs / Kokoro where mobile runtime and voice license pass | Narration and localized voice. Voice assets licensed independently. |
| 9 | Audio intelligence | Compact sound-event, music/speech separation or audio tagging models | Detect silence, clipping, ambience and speech/music segments. |
| 10 | Motion / camera / quality | Existing Rust MiniLab classifier plus compact optical-flow/pose/shot-quality specialists | Camera movement, shot type, stability, pacing and edit recommendations. |

This is a model-family plan, not a claim that all ten are already implemented or that all will run on every handset. Start with a small language model, ASR/TTS or motion utility pack, then progressively add compatible packs.

### Video model truth

As of this research pass, the newest general Wan API generation is newer than the newest broadly downloadable Wan weights. Wan 3.0 / Wan 2.7 hosted capabilities must not be mistaken for local downloadable weights. Wan2.2 remains the key general open-weight baseline; Qualcomm's MobileWan research demonstrates a 5B Wan2.2-derived model on a Snapdragon 8 Gen 6-class device, but that result is not proof of compatibility with MediaTek, Exynos, Tensor or older Snapdragon phones. Treat MobileWan as a device-specific research target until we port and verify the released code/checkpoint.

## 6. Device tiers and universal Android strategy

Detect, do not assume: Android API level, ABI, SoC/vendor, CPU cores and instruction sets, RAM, available storage, GPU/NPU delegates, thermal state and battery state. Build a capability profile and run a short benchmark before enabling a model.

- **Tier A — broad Android / CPU fallback:** app, database, workflow engine, editing, FFmpeg, small quantized language/utility models, lightweight vision/audio tasks. No neural video promise.
- **Tier B — capable modern Android GPU/NPU:** larger quantized LLM, mobile image generation, faster vision/audio and selected compact video experiments.
- **Tier C — supported flagship accelerator:** experimental MobileWan or other large mobile diffusion models only after exact SoC/backend validation, thermal and sustained-generation testing.
- **Desktop/laptop training tier:** larger local training and dataset preparation; optional, not required to use the Android product.

A phone's CPU may outperform older desktop CPUs in some workloads, but mobile thermal limits, unified RAM, storage bandwidth and sustained power are different constraints. Accelerators are optional. No single model should be assumed to run on every Android phone.

## 7. Model downloads and first-run experience

The APK contains the application, runtime libraries and small metadata—not multi-gigabyte weights.

1. Install a small APK.
2. First launch detects hardware, storage and connectivity.
3. Show a compatibility-based recommended starter pack with exact sizes and licenses.
4. Download only the selected packs from official/verified model sources with resumable HTTP range support, checksum verification, free-space checks, pause/resume, Wi-Fi-only setting and clear progress.
5. Verify the model manifest and files before registering the model as ready.
6. Download optional models on demand; allow deletion/re-download without losing user projects.
7. Model updates are pinned/versioned and can be rolled back.

Never silently download every model. The total size can be many gigabytes and some models will be incompatible. Provide an optional “download all compatible packs” action with a storage estimate, not a mandatory first-run download.

## 8. MiniLab: learn from day one without poisoning training data

The learning pipeline begins on day one, but **logging a result is not the same as having a valid training example**.

Capture for every job: task type, input provenance, model and revision, prompt/template, settings, output hash, device/runtime, latency, memory, technical QA, human rating, edits/rejections and campaign metrics where supplied. Store raw user/customer assets separately from derived features.

Training pipeline:

1. Capture candidate examples and immutable provenance metadata.
2. Separate synthetic model output, licensed public data, user-owned data and customer assets.
3. Require explicit dataset-level permission and per-asset training eligibility; default false.
4. Deduplicate by content hash and near-duplicate checks.
5. Validate labels and collect human ratings/corrections; keep train/validation/test splits isolated by source or campaign to avoid leakage.
6. Train small specialist models locally when the device has enough memory, power and thermal headroom. Pause/resume and schedule charging/idle operation.
7. Start with small classifiers, rankers, shot-quality predictors, prompt/brief routing and recommendation models. These can learn from actual Northstar outcomes much earlier than a new video foundation model.
8. For LLM/image/video fine-tuning, use a compatible base checkpoint and an appropriate method (LoRA/adapters/distillation) only where runtime/training code and licenses permit. Full foundation-model training is not a phone-first task.
9. Evaluate against held-out data and a fixed baseline; reject regressions and memorization/privacy failures.
10. Quantize/package, sign the manifest, version checkpoints and retain rollback.
11. Never let a model self-approve its own training data, rights or release.

Generated output may be used as a candidate example only when the relevant model license, source rights and Northstar training policy allow it. Customer media is not training data by default. Do not train on outputs from a model whose license forbids it (for example, the relevant Hunyuan restrictions). Feedback can improve ranking, templates and small task models without retraining a giant foundation model.

## 9. Complete media-company workflow

**Research → Brief → Creative → Production → QA → Publish → Measure → Learn**

- Trend desk: search public sources and platform discovery endpoints; save URL, timestamp, region, topic, evidence and confidence. Trending data requires internet and may be limited by platform API access. Never invent live trend data while offline.
- Strategy: audience, market, campaign objective, channel, content calendar and KPI.
- Creative: concepts, scripts, multi-shot storyboard, per-shot prompts, references, narration and captions.
- Production: local image/video/audio inference where a compatible model is installed; otherwise editing/assembly tools clearly label non-neural/procedural output.
- Post-production: timeline, crop, transitions, subtitles, audio mix, loudness, thumbnail and export presets.
- QA: technical validation, factual review, brand review, rights/provenance review and human creative approval.
- Publishing: OAuth, platform API capability matrix, scheduling and upload status; require human confirmation for first release and provide safe retries/idempotency.
- Analytics: collect available post insights and user-provided exports, compare content variants and explain evidence.
- Learning: convert permitted feedback and outcomes into curated training candidates.

## 10. Android security and reliability

- Encrypt local tokens and sensitive project data using Android Keystore-backed keys.
- Use OAuth PKCE where the platform supports it; no client secrets in APK.
- Least-privilege permissions; no broad file access unless required.
- Sandboxed model/file paths, hash verification, archive path traversal protection and signed model manifests.
- Download allowlist and redirect validation; protect against malicious model files and supply-chain changes.
- Background work via WorkManager with constraints, resumability and cancellation; foreground service only for user-visible long generation where Android policy permits.
- Thermal/battery-aware scheduler, low-storage protection and crash-safe checkpoints.
- Audit external actions; no auto-publish, paid purchase, account creation or contract acceptance without explicit user authorization.
- Keep publication and training rights separate for every asset.

## 11. Implementation sequence

### Phase 0 — blueprint and repository cleanup rules
- Keep this blueprint and a single source-of-truth model registry.
- Mark legacy/provider-only modules clearly; remove dead GPU/Kaggle/Cloudflare deployment scaffolding only after reference search and test proof.
- Do not remove Python functionality before Rust parity.

### Phase 1 — Android shell and CI
- Add native Kotlin/Jetpack Compose app, Gradle wrapper, manifest, navigation, local database, permissions and GitHub Actions APK build.
- App launches into a real Northstar dashboard, not a webview or Cloudflare page.
- Build debug APK artifact and test install/launch on emulator.

### Phase 2 — Rust core bridge
- Expose stable versioned JNI interfaces for health, capabilities, queue, project CRUD and local media jobs.
- Port/migrate SQLite and workflow APIs in vertical slices with fixture parity.
- Retain current Python runtime only as migration reference; no parallel production writes.

### Phase 3 — Model Center
- Device capability probe, model manifest schema, download manager, integrity verification, storage manager and model status UI.
- Add one small local LLM runtime and one tiny utility model; prove true offline inference.

### Phase 4 — Studio production
- Complete brief/script/storyboard, multi-shot assets, local editing/FFmpeg, subtitles, audio, exports and project recovery.
- Add image and video model adapters by measured device tier.

### Phase 5 — Publishing and trends
- Research connectors, OAuth PKCE, platform-specific upload/schedule APIs, approval flow and analytics imports.
- No generic promise that every platform permits automatic publishing.

### Phase 6 — MiniLab learning loop
- Feedback capture, rights-aware dataset builder, small-model trainer, held-out evaluation, quantization, model cards and rollback.
- First live learning target: shot/creative ranking or quality model trained from approved, human-labelled Northstar results.

### Phase 7 — flagship video research
- Port and benchmark MobileWan/Wan-derived mobile runtime on exact supported SoCs.
- Compare latency, memory, thermal behaviour, clip quality, power and licence.
- Do not advertise universal Wan support until device-matrix tests pass.

## 12. Release acceptance criteria

A Northstar APK is not “fully functional” until:
- It installs and launches on a defined range of Android versions/ABIs.
- It operates core projects and local media workflows without internet.
- At least one real model runs locally with network disabled after download.
- Model downloads resume, verify hashes and survive app restarts.
- Device tier gating prevents incompatible model execution.
- A real video export is playable and QA-verified.
- Trend research works online and clearly reports unavailable sources offline.
- Publishing works only for platform APIs actually approved and tested.
- Feedback creates a provenance-backed candidate dataset; a small model trains, evaluates on held-out examples and can be rolled back.
- Privacy, security, rights, thermal and low-storage tests pass.

**Truthful initial release target:** a functioning Android media-company workspace with local production, downloadable model packs, at least one local inference model, online trend research, publishing integrations where API access allows, and a first small-model learning loop. Full photorealistic Wan-class generation on every Android handset is not a valid universal acceptance criterion.
