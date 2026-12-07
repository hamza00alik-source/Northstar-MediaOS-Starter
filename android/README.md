# Northstar Android app

This is the native Android application target. It is not a WebView and does not depend on a hosted page.

## Build locally

Requirements: JDK 17, Android SDK platform 35, Android build tools, Gradle 8.9.

From this directory:

```bash
gradle --no-daemon :app:assembleDebug
```

The debug APK is written to `app/build/outputs/apk/debug/app-debug.apk`.

To pin the model-catalogue public key in a trusted build:

```bash
gradle --no-daemon -PmodelCatalogPublicKey="$MODEL_CATALOG_PUBLIC_KEY" :app:assembleDebug
```

The public key is an X.509 SubjectPublicKeyInfo DER value encoded as Base64. Never commit the private signing key. Without a pinned public key, the signed catalogue verifier rejects manifests.

GitHub Actions workflow: `.github/workflows/android-apk.yml`. It builds and uploads a debug APK artifact when Android source or the workflow changes.

## Current implementation

- Native Kotlin + Jetpack Compose shell, Home, Model Center and MiniLab screens.
- Device profile probe (RAM, free app storage, CPU cores, ABI, Android version and reported SoC).
- Ten model-family research candidates with rough device-tier labels.
- App-specific DownloadManager service with HTTPS, file-size, SHA-256 and storage checks.
- ECDSA/SHA-256 signed catalogue verifier and build-time public-key property.
- Local training-feedback metadata journal with training eligibility disabled by default.

The catalogue verifier and downloader are not yet connected to the Model Center. No real signing key, signed catalogue or verified model pack is configured, so the app does not currently offer model downloads. No inference runtime is integrated yet.

## Product rules

- APK contains app/runtime code and manifests, not multi-gigabyte model weights.
- Model packs are downloaded separately and verified before use.
- No cloud inference.
- Internet is used for research, downloads, platform APIs and updates.
- Local inference should continue offline after required packs are installed.
- Never silently download every model; show storage and compatibility before optional packs.
- Never train on user/customer media unless rights and explicit training approval are recorded.
