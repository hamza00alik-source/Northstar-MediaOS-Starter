# Northstar MediaOS

**Northstar is becoming a native, mobile-first, offline AI media studio.**

The Android phone is a first-class compute device. Northstar uses its CPU, GPU,
supported NPU/AI accelerator, media codecs, RAM and storage through
hardware-aware local runtimes. Windows support will follow on the same Rust
core and project format.

## Non-negotiable architecture

- No cloud inference or hosted AI APIs.
- No Cloudflare, Supabase or Agnes dependency.
- No paid inference services.
- Native Android APK, not a hosted page.
- Rust-first production, timeline, dataset and model-management core.
- Small specialist models for language, vision, image, video, speech, audio and motion.
- Local model import and local SQLite storage.
- Training data captured from real production outcomes from day one.
- Generated outputs are not automatically treated as ground truth. Only
  rights-cleared, human-reviewed, high-quality examples enter training.
- Windows support later, reusing the same core.

## Repository map

- `android/` — native Kotlin/Jetpack Compose APK foundation.
- `rust/northstar-core/` — Rust production, queue, media, timeline, learning
  and dataset core.
- `mediaos/` — legacy Python control plane retained during migration.
- `research/` — model evaluation, experiments and small-model research.
- `docs/MOBILE_FIRST_LOCAL_ARCHITECTURE.md` — full mobile-first blueprint.
- `docs/MODEL_EVALUATION.md` — model/license/hardware research.

## Android foundation status

The current Android foundation includes:
- Compose Studio / Models / Learning screens.
- Device RAM, CPU, storage and ABI profile.
- Local model import for GGUF, LiteRT/TFLite, ExecuTorch and ONNX files.
- App-private model storage and SHA-256 verification.
- Local SQLite capture of actual model outputs and feedback.
- Training manifest export limited to reviewed, rights-cleared samples.
- No `INTERNET` permission in the Android manifest.

This is the APK foundation, not yet a completed production media studio. Native
model inference, JNI integration, media editor, category trainers and real
neural image/video generation remain active implementation work.

## Build

Use Android Studio with JDK 17 and Android SDK 35. Open the `android/` folder
as the Gradle project and build `app`.

The APK deliberately has no network permission. Model packages are imported
locally; no background downloader or remote fallback exists.

## Rust core

From `rust/northstar-core`:

```bash
cargo test --locked
```

The Rust dataset store is rights-aware and modality-specific. It requires
training rights, human review and a minimum quality score, and prevents source
groups from leaking across train/validation/test splits.

## Learning from real work

Northstar captures every local generation receipt with model revision,
input/output hashes, project/source group, license, feedback and rights state.
Only approved examples can enter training snapshots. Category-specific
trainers will update small adapters or student models after sufficient
examples and held-out evaluation. No self-training loop may promote its own
outputs without independent evaluation.

See [the mobile-first architecture](docs/MOBILE_FIRST_LOCAL_ARCHITECTURE.md).
