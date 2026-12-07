# Native Android MiniLab bridge

Northstar Android packages a small Rust `cdylib` as `libnorthstar_minilab.so` for
`arm64-v8a`, `armeabi-v7a`, and `x86_64`. Kotlin calls it through JNI from the
MiniLab screen. The native crate is intentionally dependency-light and separate
from the server-oriented `northstar-core` crate, whose SQLite/HTTP dependencies
are not suitable to pull wholesale into an Android NDK build.

## Current executable capability

The MiniLab screen can load the native library and run a deterministic CPU
training demonstration. It trains a two-class softmax linear classifier from
scratch over six synthetic two-feature examples, then reports training accuracy.
The demo runs on-device, performs no network calls, and downloads no model.

Build locally (with Android NDK installed):

```bash
rustup target add aarch64-linux-android armv7-linux-androideabi x86_64-linux-android
cargo install cargo-ndk --locked
cargo ndk --target arm64-v8a --target armeabi-v7a --target x86_64 --platform 26 \
  build --release --manifest-path rust/northstar-minilab-mobile/Cargo.toml \
  --out android/app/src/main/jniLibs
cd android && gradle :app:assembleDebug
```

## Explicit limitations

This proves the Rust-to-Android native execution path and a tiny CPU training
loop only. It is not a language model, image model, audio model, video model,
or video generator. The synthetic demo is not a production training dataset.
Production MiniLab still needs approved dataset ingestion, deterministic
train/validation/test separation, checkpoint persistence, evaluation gates,
quantization, model registry, resource limits, cancellation and recovery.
