# Northstar device-adaptive local model strategy

Status: mobile-first update, 2026-12-06.

Northstar treats the modern phone SoC as a heterogeneous AI computer, not as a
small CPU-only laptop. The runtime must measure the actual device and use CPU,
GPU, NPU/AI accelerator, ISP and media codecs where compatible.

## Device capability profile

Collect at runtime:
- Android version and ABI;
- total/available RAM and app heap limit;
- available app storage;
- CPU core count and supported instruction sets;
- available Vulkan/OpenCL/NNAPI or vendor runtime support;
- model-specific delegate/operator compatibility;
- thermal state, battery state and free memory before each job.

Do not infer NPU compatibility from the phone brand or chipset family alone.
A model may use CPU for some operators and GPU/NPU for others. Always benchmark
real execution and report the selected backend.

## Model routing

| Workload | Runtime |
|---|---|
| Small LLM | llama.cpp ARM64 / GGUF |
| Compact vision and image models | LiteRT CPU/GPU/NPU |
| Custom exported neural models | ExecuTorch XNNPACK/Vulkan |
| Northstar logic and dataset pipeline | Rust |
| Video encode/decode | Android MediaCodec; FFmpeg for advanced mux/render |

Official references:
- https://developer.android.com/ai/custom
- https://developers.google.com/edge/litert/next/npu
- https://docs.pytorch.org/executorch/stable/backends/vulkan/vulkan-overview.html
- https://github.com/ggml-org/llama.cpp/blob/master/docs/backend/OPENCL.md

## Initial model families

1. Qwen3.5-0.8B / Qwen3-0.6B: language and compact multimodal understanding.
2. DreamLite 0.39B: image generation/editing research candidate.
3. Wan2.1 VACE-1.3B: teacher/reference candidate only; not promised to run on
   Android.
4. Whisper tiny: local transcription.
5. Kokoro-82M LiteRT-LM: local TTS.
6. MediaPipe Pose: motion/continuity analysis.
7. Northstar's own small temporal-video student: research target 0.1–0.5B
   parameters, beginning with short low-resolution clips and distilled
   supervision where rights permit.

## Training loop

Actual production outputs are captured with provenance. Only rights-cleared,
human-reviewed, quality-approved results enter a modality-specific dataset.
Dataset groups are kept source-disjoint across train/validation/test. Train
small adapters, ranking heads and distilled students; compare against a frozen
baseline and keep rollback checkpoints. Never train blindly on every generated
output.

## Hardware behavior

- Prefer accelerator inference when the model and operators are supported.
- Fall back to CPU only if memory and latency preflight pass.
- Reduce batch, frame count, resolution or context before rejecting a job.
- Pause training/generation when Android reports thermal pressure or low
  resources.
- Never silently send a job to a server.

## Non-goal

This plan does not claim that Wan, LTX, CogVideoX or a large diffusion
transformer can run on every phone. Northstar will build smaller, device-adaptive
models and increase capability through measured experiments.
