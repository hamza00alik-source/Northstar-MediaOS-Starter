# Northstar Mobile Model Compatibility Register

Last reviewed: 2026-12-07

This register distinguishes models that are genuinely designed for mobile/edge use from models that merely have small parameter counts. A model is not an app feature until its exact weights, licence, tokenizer/pre/post-processing, runtime adapter, and on-device tests are all integrated.

## Device tiers used by Northstar

| Tier | Practical target | Guidance |
|---|---|---|
| A — entry | 2–3 GB RAM, CPU only, little free storage | Small text models and classical vision/audio tasks; avoid diffusion/video generation |
| B — mainstream | 4–6 GB RAM, CPU and possibly mobile GPU/NPU | 0.3B–1B quantized LLMs, speech, detection, OCR, selected image generation with supported accelerators |
| C — flagship | 8 GB+ RAM, recent GPU/NPU, high thermal headroom | Larger multimodal models, accelerated diffusion, experimental mobile video generation |

RAM requirements are estimates, not promises. Android reserves memory for the OS and other apps. Northstar must profile available memory, ABI, accelerator and thermal state before offering a pack.

## Text and agent models — llama.cpp / GGUF candidates

| Model | Approximate parameters | Practical pack target | Tier | Licence / notes |
|---|---:|---:|---|---|
| SmolLM2 135M Instruct | 135M | ~100–150 MB quantized | A | Verify exact quant file and licence |
| Gemma 3 270M IT | 270M | ~200–300 MB quantized | A/B | Gemma terms, not Apache-2.0 |
| SmolLM2 360M Instruct | 360M | ~250–350 MB quantized | A/B | Verify exact quant file and licence |
| MobileLLM-R1.5 360M | 359M | quantized GGUF availability/runtime format must be verified | A/B | Meta model card and weight terms must be checked |
| Qwen2.5 0.5B Instruct | 494M | ~350–450 MB Q4 | B | Apache-2.0 upstream |
| Qwen3 0.6B | 596M | ~400–500 MB Q4 | B | Apache-2.0 upstream; starter candidate |
| MobileLLM-R1.5 950M | 949M | quantized package availability to verify | B | Meta model card and weight terms must be checked |
| Gemma 3 1B IT | 1B | ~700–900 MB Q4 | B | Gemma terms |
| Llama 3.2 1B Instruct | 1.24B | ~0.8–1.0 GB Q4 | B | Meta Llama Community License |
| Qwen3 1.7B | 1.72B | ~1.1–1.4 GB Q4 | B/C | Apache-2.0 upstream |
| Phi-3.5 Mini | 3.8B | ~2.2–2.6 GB Q4 | C | Microsoft licence; high RAM requirement |

Source discovery:
- Qwen3 official GGUF: https://huggingface.co/Qwen/Qwen3-0.6B-GGUF
- MobileLLM-R1.5 model card: https://huggingface.co/facebook/MobileLLM-R1.5-950M
- Gemma 3 270M on-device deployment guide: https://developers.googleblog.com/own-your-ai-fine-tune-gemma-3-270m-for-on-device/
- LiteRT-LM / supported open models: https://developers.google.com/edge/litert

Northstar currently integrates llama.cpp with a Qwen3 prompt path. Other model families must not be advertised as runnable until prompt templates and architecture support are tested.

## Vision, OCR and image understanding

| Model / family | Task | Size / constraints | Mobile assessment |
|---|---|---|---|
| NanoDet-m | Object detection | Published 1.8 MB ncnn model | Strong entry-tier candidate; requires ncnn adapter or validated ONNX export |
| YOLO11n-seg | Detection + segmentation | Published ~6.2 MB weights | Candidate; verify export/runtime and Ultralytics licence obligations |
| MobileSAM | Promptable segmentation | Published 40.7 MB weights | Mobile-targeted but CPU benchmark varies; current published benchmark is not a low-end Android guarantee |
| FastVLM 0.5B | Vision-language | Qualcomm NPU-accelerated path | High-end / Qualcomm-focused, not universal CPU fallback |
| SmolVLM2 256M / 500M | Image and video understanding | Compact VLM family | Candidate; requires supported VLM runtime and vision preprocessing |
| PaddleOCR mobile PP-OCR | Text detection + recognition | Small mobile variants | Strong OCR candidate; integrate full detector/recognizer/postprocessing pipeline |
| MobileNetV3 / EfficientNet-Lite | Classification / frame features | Small variants | Strong entry-tier baseline |

Sources:
- NanoDet: https://github.com/Meta-Team/NanoDet
- MobileSAM and model comparison: https://github.com/ultralytics/ultralytics/blob/main/docs/en/models/mobile-sam.md
- Google LiteRT Android: https://developers.google.com/edge/litert/android
- LiteRT vision-language FastVLM sample: https://developers.google.com/edge/litert

## Speech and audio

A useful current Android reference implementation is the Apache-2.0 Soniqo speech Android SDK:
https://github.com/soniqo/speech-android

Its published model inventory includes:
- Parakeet-EOU 120M ONNX INT8: about 153 MB download and 232 MB peak memory, 25 European languages.
- Parakeet TDT v3: about 891 MB and 1.1–1.3 GB peak memory.
- Canary 180M Flash: about 273 MB and ~780 MB peak memory, English/German/Spanish/French.
- Kokoro 82M TTS: about 330 MB download, published ~640 MB peak memory; language/voice packs vary.
- Silero VAD: under 10 MB, very low memory.
- Supertonic-3 LiteRT TTS: published ~832 MB peak memory.

These figures are from the project's published benchmarks on a Galaxy S23 Ultra; Northstar must benchmark its own supported devices. Model/voice licensing is separate from the SDK licence and must be checked per asset before redistribution.

Other candidate families:
- Whisper tiny/base via whisper.cpp or supported LiteRT pipeline.
- Moonshine small via LiteRT.
- YAMNet for audio event classification.

## Image generation

### Q-Dream mobile diffusion bundles

Repository: https://huggingface.co/Q-P1NG/qdream-models

- Text-to-image 512×512.
- MNN INT8 U-Net + TAESD decoder + LCM sampler.
- Repository reports offline CPU operation on arm64 phones with 6 GB RAM or more; fastest NPU paths are Qualcomm Snapdragon 8 Gen 2 / 8 Gen 3 / 8 Elite and newer bundle variants.
- Bundles are around 1.01 GB each.
- The repository uses a custom Q-Dream model licence. Review the licence before redistributing weights or bundling them.
- This is a promising Tier B (6 GB+) CPU / Tier C accelerator candidate, not a universal entry-tier feature.

Northstar needs to integrate the Q-Dream/MNN pipeline before listing it as a downloadable, runnable model.

## Video generation

Mobile video generation is no longer purely theoretical, but the available research targets flagship silicon—not arbitrary Android phones.

| Model / research | Published mobile evidence | Northstar target |
|---|---|---|
| Qualcomm Neodragon | Full pipeline ~4.945B parameters, ~3.5 GB peak RAM, Qualcomm research; uses a companion image-generation pipeline | Tier C research candidate; exact device and decoder compatibility must be tested |
| Qualcomm MobileWan | Based on Wan2.2 5B; 5-second 480×832/16 FPS; report describes 20-second latency on Snapdragon 8 Gen 6 with W8A16 | Tier C only; not compatible with ordinary CPU-only devices; Qualcomm Responsible AI licence applies |
| MOVD (WACV 2026) | Mobile-oriented video diffusion framework, research code based on Open-Sora | Research candidate; no assumption of general Android app-ready weights |
| Wan2.1 / Wan2.2 base models | Large video diffusion models | Not a low-end Android target; keep as high-end research baseline only |

Sources:
- Neodragon model card: https://huggingface.co/Qualcomm-AI-Research/Neodragon
- MobileWan model card: https://huggingface.co/Qualcomm-AI-Research/mobilewan
- MobileWan project: https://qualcomm-ai-research.github.io/MobileWan/
- MOVD: https://github.com/eai-lab/MOVD

MobileWan is a significant development, but it is not a general low-resource Android model: its published target is Snapdragon 8 Gen 6-class hardware and the released package has a Qualcomm Responsible AI licence. Do not download it automatically to ordinary phones.

## Runtime strategy for Northstar

- GGUF language models: existing llama.cpp JNI runtime.
- Vision/audio/OCR and quantized diffusion: LiteRT (CompiledModel) where a supported export exists; ONNX Runtime where the graph is validated; specialist runtimes such as MNN/ncnn only when required by the model.
- Speech: evaluate Soniqo's Android SDK as a complete reference integration rather than reimplementing its model pipeline piecemeal.
- Video generation: keep a capability-gated research track; never claim Wan/Neodragon/MobileWan works until the full pipeline is packaged and tested on target devices.
- All packs: require a pinned revision, exact files, checksums, licence URL, size, runtime, ABI/accelerator requirements, minimum free storage and measured peak RAM. Do not auto-download large packs on first launch.
- Users select model packs; keep model files in app-private storage and keep project data independent of app upgrades.

## Current implementation status

Northstar has a llama.cpp CPU integration and two built-in GGUF language packs (Qwen3 0.6B and SmolLM2 360M). It does not yet contain operational image generation, speech, OCR, general VLM, or video generation pipelines. The ONNX component currently inspects ONNX graphs; that is not equivalent to running every task model.

This register is a research inventory, not a claim that every listed model is downloadable or operational inside Northstar.
