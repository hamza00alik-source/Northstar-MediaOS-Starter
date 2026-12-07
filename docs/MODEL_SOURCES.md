# Northstar model sources

This file records the provenance of model weights enabled by the built-in catalogue.

## Qwen3 0.6B GGUF — starter language model

- Upstream quantized model: https://huggingface.co/QuantFactory/Qwen3-0.6B-GGUF
- Pinned revision: `81496c52a327f2d003b5d6384b69a35cc59d4c01`
- File: `Qwen3-0.6B.Q3_K_M.gguf`
- Direct download: https://huggingface.co/QuantFactory/Qwen3-0.6B-GGUF/resolve/81496c52a327f2d003b5d6384b69a35cc59d4c01/Qwen3-0.6B.Q3_K_M.gguf
- Approximate file size: 414 MB (the app verifies the exact file using SHA-256 rather than trusting the rounded display size)
- SHA-256: `8e2f3ff6f718dbc76616a2f509341675262b8a864996bca6877a4557bdb5c88a`
- Licence: Apache-2.0, as identified by the model repository; upstream licence text: https://huggingface.co/Qwen/Qwen3-0.6B/blob/main/LICENSE
- Runtime: Northstar's bundled llama.cpp CPU JNI runtime
- Modality: text generation
- Device guidance: intended as a small starter language model; the app checks available RAM and storage before automatic first download.

The model file is not stored in the APK or this Git repository. It is downloaded directly from Hugging Face by the user's device, then SHA-256 checked before the app enables inference.

## Video generation research baseline — not a mobile download

- Official code and model family: https://github.com/Wan-Video/Wan2.1
- The official project documents about 8.19 GB GPU memory for its 1.3B text-to-video model. This is not an ordinary Android CPU target and is not enabled as a mobile download in the current app.
- Do not label a Wan storyboard, prompt, or exported sequence as neural video generation. The feature is not operational until a supported inference runtime and tested model are integrated.

## SmolLM2 360M Instruct GGUF — optional compact language model

- Quantized model repository: https://huggingface.co/bartowski/SmolLM2-360M-Instruct-GGUF
- Pinned revision: `ab928a97ee49f3a015f35194879f68211291d6ca`
- File: `SmolLM2-360M-Instruct-Q4_K_M.gguf`
- Direct download: https://huggingface.co/bartowski/SmolLM2-360M-Instruct-GGUF/resolve/ab928a97ee49f3a015f35194879f68211291d6ca/SmolLM2-360M-Instruct-Q4_K_M.gguf
- Approximate file size: 271 MB
- SHA-256: `2fa3f013dcdd7b99f9b237717fa0b12d75bbb89984cc1274be1471a465bac9c2`
- Licence: Apache-2.0, model repository identifies this licence; upstream model: https://huggingface.co/HuggingFaceTB/SmolLM2-360M-Instruct
- Runtime: llama.cpp CPU JNI; ChatML prompt format
- Modality: text generation
- Northstar status: optional downloadable pack; not auto-installed on first launch.
