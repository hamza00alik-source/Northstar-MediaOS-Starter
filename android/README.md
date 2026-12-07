# Northstar Android app

This is the native Android application target. It is not a WebView and does not depend on a Cloudflare-hosted page.

## Build locally

Requirements: JDK 17, Android SDK platform 35, Android build tools, Gradle 8.9.

From this directory:

```bash
gradle --no-daemon :app:assembleDebug
```

The debug APK is written to `app/build/outputs/apk/debug/app-debug.apk`.

GitHub Actions workflow: `.github/workflows/android-apk.yml`. It builds and uploads a debug APK artifact when Android source or the workflow changes.

## Current implementation status

- Native Kotlin + Jetpack Compose application shell: added.
- Internet/network permissions: added.
- Initial device profile probe (RAM, free app storage, CPU core count, ABI, Android version and reported SoC): added.
- Model Center UI, verified download manager, inference runtime, social OAuth, publishing, MiniLab UI and JNI integration: not implemented yet.
- Device tier shown by the initial probe is only a coarse screening hint. Exact model compatibility must be tested against the model, runtime, chipset and thermal profile.

## Product rules

- APK contains app/runtime code and manifests, not multi-gigabyte model weights.
- Model packs are downloaded separately, verified by SHA-256 and installed only when compatible.
- No cloud inference.
- Internet is used for research, downloads, platform APIs and updates.
- Local projects and model inference should continue offline after required packs are installed.
- Never silently download every model; show storage and compatibility before optional packs.
