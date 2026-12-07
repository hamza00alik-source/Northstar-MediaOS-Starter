# Android local language inference runtime

Last updated: 2026-12-07

## First runtime

Northstar's first real pretrained-model runtime is a CPU-only Android JNI integration of upstream [llama.cpp](https://github.com/ggml-org/llama.cpp). The Android build checks out upstream source at CI build time; no third-party source or model weights are bundled into the app repository.

- Android JNI bridge: `NorthstarLlamaRuntime.kt` and `android/app/src/main/cpp/llama_jni.cpp`.
- CMake builds the upstream llama.cpp CPU library and the Northstar JNI bridge.
- Model files remain separate app-private downloads, not APK assets.
- Runtime loads a local GGUF path only; catalogue verification and SHA-256 checks remain mandatory before model use.
- Initial prompt formatting targets Qwen3 ChatML. Other model families need their own tested chat-template adapters.
- CPU-only: GPU offload is disabled. Thread count and context length are bounded.
- The JNI runtime is an initial arm64 Android target; other ABIs must not be advertised as supported until their native build and device tests pass.

## First model target

Evaluate an official Qwen3 0.6B checkpoint converted to a GGUF Q4 quantization. Qwen3-0.6B is Apache-2.0 according to the official model card, but a specific GGUF conversion is a separate artifact: verify its exact source, conversion provenance, licence notice, file size, SHA-256, tokenizer and chat template before publishing it in Northstar's signed catalogue.

No model weights are included in this change. There is no model download until the catalogue is signed and contains a verified exact GGUF artifact.

## Safety and lifecycle

- Only load a file returned by the verified ModelPackManager path; never accept arbitrary external paths from UI input.
- Load/generate/close work must run on Dispatchers.IO, not the Compose main thread.
- Keep only one loaded language model session at a time initially.
- Close sessions when leaving the inference workflow or before loading another model.
- Treat out-of-memory, invalid GGUF, context overflow and native errors as recoverable failures; do not crash the app.
- The JNI generation method is a prototype and currently returns a complete string rather than streaming tokens.
- No network access is used by inference.

## Current limitations

This is a runtime foundation, not a complete Northstar AI media stack. It does not generate images, video, speech or music. The initial Qwen3 adapter must be tested with a real signed GGUF pack on physical arm64 devices before it can be marked production-ready. Runtime compilation in CI does not prove device-level inference performance or thermal stability.
