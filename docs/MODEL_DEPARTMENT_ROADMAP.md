# Northstar model departments and pretrained-model plan

Last updated: 2026-12-07 (multi-runtime update)

## Current count and what it means

Northstar Model Center now lists **18 specialist model departments**. These are department-level candidates, not 18 installed or downloadable model packs; candidate slots are not unique approved downloads. A family can later contain multiple model packs (for example, tiny, small, multilingual, or device-accelerated variants), so there is no fixed total-download limit.

**Currently downloadable model packs: zero by default.** The repository has no production catalogue URL, pinned catalogue public key, approved signed pack URLs, verified file hashes/sizes, or completed per-artifact redistribution approvals. Do not display a research candidate as a ready-to-download model. The signed catalogue mechanism must approve each exact pack before the app offers it.

## Department coverage

| Department / capability | Candidate pretrained model families | Intended role | Status |
|---|---|---|---|
| Creative planning | Qwen small quantized language checkpoints | Briefs, scripts, captions, shot prompts and workflow planning | Candidate; runtime not integrated |
| Visual research | Small Qwen-VL checkpoints | Understand reference images and describe scenes | Research candidate |
| OCR & documents | PaddleOCR mobile models | Read product labels, posters, documents and screenshots | Research candidate |
| Image creation | Stable Diffusion 1.5 / SD-Turbo / compact mobile DiT | Generate artwork and campaign images | Research; Android runtime not integrated |
| Image editing | Lightweight segmentation, RMBG, restoration and super-resolution models | Remove backgrounds, isolate subjects, clean and upscale images | Candidate; runtime not integrated |
| Video creation | Qualcomm MobileWan; Wan2.2 TI2V-5B as research baseline | Local text/image-to-video generation | Research only; strict hardware gate |
| Video analysis | Lightweight frame encoders + Northstar Rust temporal tools | Shot boundaries, keyframes, scene/continuity checks | Partial Rust foundation |
| Speech-to-text | Whisper Tiny through sherpa-onnx-compatible runtime | Transcription and subtitle source text | Candidate; runtime not integrated |
| Text-to-speech | Piper / sherpa-onnx voice packs | Voiceovers and narration | Candidate; per-voice licence review |
| Audio analysis | Compact audio tagging/event classifiers | Silence, clipping, speech/music and sound-event detection | Research candidate |
| Music & sound | Compact text-to-audio research models | Background music, ambience and sound effects | Research only; hardware/licence gates |
| Motion & quality | Northstar MiniLab classifier + compact specialists | Pacing, shot ranking, motion and output-quality scoring | Partial Rust foundation |
| Semantic search | Small multilingual sentence-embedding models | Find briefs, media assets and past work by meaning | Research candidate |
| Translation | Small multilingual translation models / Qwen | Localize captions, scripts and subtitles | Research candidate |
| Safety & rights review | Compact text/image moderation models + deterministic checks | Flag outputs for human review | Research candidate; never replaces human review |
| Subtitle alignment | Whisper timestamps / forced-alignment specialists | Timed subtitle tracks and audio-text alignment | Research candidate |\n| Workflow/code assistance | Qwen2.5-Coder 0.5B / small code models | Structured production workflow assistance | Research candidate |\n| Creative QA and analytics | Northstar MiniLab classifiers / small language model | Export checks, variant ranking and campaign summaries | Partial Rust foundation |

## Practical pretrained-model shortlist

These are research starting points, not an assertion that every model is suitable for every Android phone:

- **Language:** a small Qwen open-weight checkpoint in a supported quantized format. The Qwen family spans text, vision, audio and tool-use models, but each checkpoint has its own architecture, licence and runtime needs. See the [Qwen model documentation](https://qwen.readthedocs.io/en/v2.5/getting_started/concepts.html) and [official Qwen repositories](https://github.com/QwenLM).
- **Image generation:** Stable Diffusion 1.5 or a distilled/turbo variant is a more realistic first Android experiment than large image models. Local diffusion implementations show that Android support depends heavily on the inference backend, chipset and memory; this is not universal compatibility.
- **Video generation:** Qualcomm's MobileWan research adapts the Wan2.2 5B lineage for a Snapdragon-powered phone. Its published target is 5 seconds at 480×832 and 16 FPS, with reported 20-second generation latency on Snapdragon 8 Gen 6 under optimized W8A16 deployment. This is a specialist high-end-device path, not a promise for entry-level or MediaTek devices. The original Wan2.2 TI2V-5B checkpoint is listed at about 34.2 GB and its upstream example calls for a GPU with at least 24 GB VRAM, so the unmodified original is not a practical universal phone download.
- **Speech recognition:** Whisper Tiny converted for sherpa-onnx is a candidate; model files and runtime must be packaged and benchmarked separately.
- **Speech generation:** Piper voices can run with sherpa-onnx, but each voice pack's licence and language must be checked individually.
- **OCR, embeddings, music/audio, safety and alignment:** choose compact models only after Android runtime, supported ABI, memory, licence, file size and benchmark tests are completed.

## How many models should a phone download?

Not all 16 families should be downloaded automatically. The app should:

1. Detect device RAM, ABI, Android version, chipset/NPU and free storage.
2. Offer only packs that pass the model's declared hardware and runtime requirements.
3. Show exact download size, required free space, licence, language/modality, and expected capability before download.
4. Keep one small language model as the optional starter pack only after the signed catalogue is provisioned and the user opts in.
5. Download other specialists only when the user enables that department.
6. Keep video generation opt-in and restricted to tested hardware tiers.
7. Verify the signed catalogue, file size and SHA-256 before marking any pack installed.
8. Allow users to remove packs and retain project files independently of model storage.

## What is not a model download

Research, social posting, scheduling, account connection, analytics, export, asset management and workflow orchestration are **app services**, not necessarily pretrained models. They need native code and platform integrations. They must not be falsely represented as covered just because the app has a language model.

## Licensing and training rules

- Source code, pretrained weights, training datasets, and fine-tuned checkpoints are separate assets with separate terms.
- Verify the licence for each exact checkpoint and each voice/dataset before redistribution or in-app download.
- Never assume that public availability permits commercial use or redistribution.
- Do not automatically train on user/customer media. Require explicit rights/provenance approval and preserve revocation.
- Fine-tuning or distillation does not make upstream licence obligations disappear.

## Implementation boundary

The present Android app has a signed-catalogue verifier and a model-pack download/verification path, but the production signing key, catalogue endpoint and approved pack records have not been provisioned. The Android app now includes a CPU llama.cpp path for compatible GGUF text models and ONNX Runtime Android 1.32.0 for opening compatible ONNX graphs. ONNX task-specific preprocessing/postprocessing is not yet implemented. Image diffusion, Whisper/sherpa-onnx speech, TTS, and Wan video generation runtimes are not yet integrated. MiniLab's current Rust CPU classifier is a tabular starter, not a generative media trainer.


## Multi-runtime implementation update (7 December 2026)

Northstar is no longer designed around a single Qwen runtime:

- **GGUF text models:** llama.cpp CPU JNI bridge is integrated. It is currently wired to the Qwen3 ChatML prompt format in the smoke-test action; other GGUF models need their own verified chat templates/tokenizer metadata before being advertised as supported.
- **ONNX specialists:** ONNX Runtime Android 1.32.0 has been added as a shared CPU runtime. Model Center can open an installed, signed ONNX pack and display its input/output tensor names. This is a graph-load/contract inspection, not yet a full task inference pipeline.
- **Target ONNX departments:** OCR, compact image classification, audio tagging/VAD, embeddings and compact safety classifiers. Each needs model-specific input preprocessing, output decoding, labels/tokenizers and benchmark tests.
- **Speech:** sherpa-onnx is the preferred dedicated offline speech runtime candidate for ASR/TTS; it is not yet packaged in the APK.
- **Image generation:** Stable Diffusion/SD-Turbo require a separate diffusion pipeline and memory-safe device backend; ONNX Runtime alone does not make them runnable.
- **Video generation:** MobileWan remains an advanced-device research target. Original Wan2.2 TI2V-5B is not a general Android download. The app must not imply that storyboard generation equals video generation.

### Candidate selection rules

- Prioritize small mobile variants, quantized weights and task-specific models.
- Check the licence of the exact model card and exact downloaded file; repository code licences do not automatically settle model-weight rights.
- Store source URL, revision/commit, licence ID/URL, file size, SHA-256, format, runtime, modality, minimum Android API, ABI and RAM/storage gates in each signed pack.
- Never add a download entry with invented size/hash, a mutable/unpinned file revision, or an unreviewed redistribution licence.
- Do not auto-download multiple models. One optional starter may be selected; all specialist packs stay opt-in and independently removable.
