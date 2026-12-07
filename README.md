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
- Local model import for GGUF, LiteRT-LM, TFLite, ExecuTorch and ONNX files.
- HTTPS internet access for model catalogue refresh/downloads and Google Trends RSS; cached models and trend snapshots remain available offline.
- App-private model storage and SHA-256 verification.
- LiteRT-LM text inference with selectable CPU, GPU or NPU backend.
- Local project create/edit/delete and persistence.
- Local Wan2.1 T2V 1.3B text-to-video integration using a quantized multi-file model pack and native stable-diffusion.cpp Vulkan engine (high-end ARM64 devices only; build and physical-device verification pending).
- Local Media3 video assembly from imported stills and footage, with optional background audio and MP4 export. This is deterministic editing/assembly, not neural video generation.
- SQLite capture of actual model outputs, model revision, prompt, hashes and source group.
- Human ratings, explicit training-rights review, source-disjoint dataset snapshots and preference pairs.
- A small on-device text preference ranker trained from reviewed real outputs.
- Internet access is restricted to HTTPS distribution/research workflows; inference, projects, learning and editing stay local. Cleartext HTTP is disabled.

This is an early operational Android foundation, not yet a completed media studio.
The Rust ARM64 JNI library is packaged, but deeper project/timeline operations are
not yet connected through JNI. Local text inference and deterministic MP4 assembly
are implemented; neural image/video/audio generation, category-specific trainers,
full timeline editing and production automation remain active work. Social publishing
and analytics are not implemented yet and will require official provider APIs and
user-authorized accounts.

## Build

Use Android Studio with JDK 17, Android SDK 36 and NDK 27.2.12479018. The project
uses AGP 8.10.1, Gradle 8.11.1 and Kotlin 2.3.0. Build the Rust ARM64 library
before assembling the APK:

```bash
rustup target add aarch64-linux-android
cargo install cargo-ndk
cd rust/northstar-core
cargo ndk -t arm64-v8a -o ../../android/app/src/main/jniLibs build --release
cd ../..
gradle -p android :app:assembleDebug
```

Open the `android/` folder in Android Studio after the native library is built.

The APK has HTTPS network access for model catalogue refreshes, Wi-Fi-only model
downloads, public trend research and future official social-platform APIs. Model
inference, project storage, learning and media editing remain on-device. Cleartext
HTTP and remote AI inference are disabled. The starter model is installed only
after the user chooses to download it; its file size and SHA-256 are checked.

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
Only approved examples can enter training snapshots. The first small text
preference model can train locally from reviewed positive and negative results.
Category-specific generative trainers will update small adapters or student
models only after sufficient examples and held-out evaluation. No self-training loop may promote its own
outputs without independent evaluation.

See [the mobile-first architecture](docs/MOBILE_FIRST_LOCAL_ARCHITECTURE.md).
