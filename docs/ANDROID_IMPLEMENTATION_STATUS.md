# Android implementation status

Last updated: 2026-12-07

## Implemented in repository

- Native Kotlin + Jetpack Compose Android application shell.
- Android internet/network permissions.
- Initial device profile probe: manufacturer/model, reported SoC, Android version, ABI, CPU cores, RAM and free app-specific storage.
- App-specific model-pack download manager using Android DownloadManager.
- HTTPS-only model URL validation, expected byte-count validation, SHA-256 verification, free-space checks, safe model filenames and app-specific model storage.
- Download state inspection, verified install lookup and removal.
- Local SQLite production feedback journal.
- Training eligibility is false by default; human approval requires a non-empty rights/provenance reference; approval can be revoked.
- Android APK GitHub Actions build workflow.
- Device-tiered model family catalogue and Android-first architecture blueprint.

## Not implemented / not verified yet

- No model checkpoint is bundled in the APK.
- No production model pack has a verified download URL, exact byte count, SHA-256, licence record and signed manifest yet. Therefore the app cannot currently populate downloadable model packs.
- No local Qwen, vision, image, audio or Wan inference runtime is integrated yet.
- The model-pack downloader is an Android service class; it is not yet connected to a Model Center screen or a signed catalogue fetcher.
- Training feedback database is implemented as a local primitive; production jobs do not yet automatically call it.
- No training dataset builder, feature extractor, training scheduler, quantization or model release workflow is integrated in Android.
- Rust core is not yet built as an Android JNI library. Existing Rust MiniLab is a CPU linear classifier, not a generative model trainer.
- Trend discovery, platform OAuth, social publishing and analytics integrations are not yet implemented in this native app.
- APK workflow has been committed, but no successful GitHub Actions run/artifact has been confirmed in this session.

## Important engineering rules

1. Never invent a model download URL, digest, size or license.
2. Do not download all model packs automatically.
3. A download is not installed until byte count and SHA-256 are verified.
4. Never make customer or generated assets training-eligible by default.
5. Keep publishing permission separate from training permission.
6. A small model trained from approved feedback must pass held-out evaluation before replacing a released model.
7. Do not remove Python MediaOS until Rust parity and migration tests pass.
8. Wan-class generation is a device-specific research target, not a universal Android promise.

## Next engineering milestones

1. Add signed model catalogue format and pinned public verification key.
2. Add model catalogue screen and wire download progress / verification / removal.
3. Build and verify the Android APK in CI.
4. Integrate one small local language model runtime and run a network-disabled inference test.
5. Add a first-party MiniLab feedback and evaluation workflow.
6. Add Rust Android target, JNI bridge and parity tests.
7. Add image/video/audio runtimes and device-specific MobileWan research.
8. Add trend discovery, OAuth publishing and analytics adapters.
\n## Latest Android UI pass\n\nThe Model Center currently shows 10 model families and explicitly marks every family as not installed. It does not fabricate download buttons or model URLs. The MiniLab screen explains that feedback capture and rights approval exist, while dataset construction, on-device training, evaluation, quantization and release remain outstanding. The Android APK must still pass CI before this UI is considered build-verified.\n