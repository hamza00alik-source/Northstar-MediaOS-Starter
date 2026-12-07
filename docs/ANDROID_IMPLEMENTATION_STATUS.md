# Android implementation status

Last updated: 2026-12-07

## Implemented in repository

- Native Kotlin + Jetpack Compose Android application shell; no WebView dependency.
- Android home navigation, Model Center screen and MiniLab status screen.
- Device profile probe: manufacturer/model, reported SoC, Android version, ABI, CPU cores, RAM and free app-specific storage.
- Ten specialist model-family candidates with rough device-tier classifications.
- App-specific model-pack download manager using Android DownloadManager.
- HTTPS URL checks, expected byte-count checks, SHA-256 verification, free-space checks, safe filenames and app-specific model storage.
- Download state inspection, verified-file lookup and model removal.
- Detached ECDSA/SHA-256 signed-manifest verifier. It checks the exact signed payload before parsing entries, validates metadata and filters unsupported Android API / ABI targets.
- Build-time Gradle property for pinning the catalogue public key: `-PmodelCatalogPublicKey=...`.
- Local SQLite production feedback journal.
- Training eligibility is false by default; human approval requires a rights/provenance reference and can be revoked.
- Android APK GitHub Actions workflow. A debug APK build and artifact upload succeeded for commit `26c088acb344b3f3fc602d5c733e9aa9ab970848`.
- Legacy browser dashboard retired and replaced with a native-Android notice.
- Python test suite passed for commit `f1cd9f848ebd21bd58edc622780397f21c04c7ef`.

## Not implemented / not yet verified

- No model checkpoint is bundled in the APK.
- No real production signing key, pinned release key, signed model manifest, production manifest URL, verified model URL/size/hash or licence approval has been provisioned. Both build properties default to empty, so catalogue loading and downloads remain disabled until a trusted public key and HTTPS endpoint are configured.
- A bounded HTTPS catalogue fetcher now verifies signed manifests before the Model Center accepts entries. Verified entries are connected to ModelPackManager with download progress, cancellation, removal and post-download SHA-256 verification. A signed catalogue may mark exactly one language-planner pack for automatic installation when the user first opens Model Center; all other packs remain manual. There is no offline manifest cache yet.
- No local Qwen, vision, image, audio or Wan inference runtime is integrated.
- The APK build and Python test suite both passed for commit `868b43561194c1cd2c0252b818909001445bc257`. The current debug APK artifact was uploaded successfully.
- Training feedback capture is a local primitive; production jobs do not yet automatically call it.
- No approved-data dataset builder, feature extractor, training scheduler, held-out evaluation, quantization or model release workflow is integrated in Android.
- A separate dependency-light Rust MiniLab crate is built as an Android JNI library for arm64-v8a, armeabi-v7a and x86_64. The Android screen runs a native CPU classifier demo and saves/reloads a small checkpoint.
- MiniLab now supports importing a UTF-8 CSV of two numeric features plus a binary label, validates row/size/class constraints, performs a deterministic stratified train/validation/test split, trains only on the training partition, reports held-out metrics and persists/reloads the checkpoint. This is a generic feature-vector classifier foundation, not a raw media model or generative trainer.
- Trend discovery, platform OAuth, social publishing and analytics integrations are not yet implemented in this native app.

## Important engineering rules

1. Never invent a model download URL, digest, size or licence.
2. Do not download all model packs automatically.
3. A download is not installed until byte count and SHA-256 are verified.
4. Never make customer or generated assets training-eligible by default.
5. Keep publishing permission separate from training permission.
6. A small model trained from approved feedback must pass held-out evaluation before replacing a released model.
7. Do not remove Python MediaOS until Rust parity and migration tests pass.
8. Wan-class generation is a device-specific research target, not a universal Android promise.

## Next engineering milestones

1. Provision a protected ECDSA signing keypair and pin its public key in the release build.
2. Publish a signed catalogue containing only model packs with verified licences, URLs, sizes and hashes.
3. Provision and publish a signed model catalogue, then test real model downloads, cancellation, checksum failures and install lifecycle.
4. Integrate the first small local language runtime and test inference with networking disabled.
5. Connect the feedback journal to production jobs and create a rights-audited export path into modality-specific feature datasets.
6. Expand MiniLab beyond the starter two-feature binary classifier: tensor/embedding datasets, multi-class heads, checkpoint metadata and resource-aware scheduling.
7. Integrate a small local inference runtime, then add image/video/audio encoders and device-specific MobileWan research.
8. Add trend discovery, OAuth publishing and analytics adapters.
