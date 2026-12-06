# MobileI2V Android preflight

Status: research candidate only; no Android runtime integration or model download is approved.

## Why it is being evaluated

MobileI2V is an image-to-video research model from HUST Vision Lab. The upstream
README describes a 0.27B-parameter model, reports 17-frame 720p/960p examples,
and includes a mobile demo. This makes it a stronger first mobile video research
candidate than assuming a desktop-first 1.3B+ diffusion pipeline can run on a
phone.

Primary sources:
- Official code and deployment notes: https://github.com/hustvl/MobileI2V
- Paper: https://arxiv.org/abs/2511.21475
- Checkpoint collection: https://huggingface.co/hustvl/MobileI2V

## Important limitations

The official repository documents Core ML exporters and an iOS app project
requiring macOS/Xcode. Its general inference example is a CUDA/PyTorch workflow.
It also depends on a video VAE and a Qwen2-0.5B text encoder. The reported 0.27B
parameter count is therefore not the complete runtime footprint.

The mobile demo is evidence worth investigating, not proof that the published
checkpoint can be installed and run in Northstar on arbitrary Android phones.
The exact mobile deployment implementation, deployable checkpoint format,
weights license, auxiliary component licenses, memory requirements and
sustained thermal behavior must be independently verified.

MobileI2V is image-to-video, not pure text-to-video. Northstar must first create
or import a still image, then condition video generation on that image.

## Third-party Android port audit

A public repository named MobileI2VConsole claims to port this model to Android
through ONNX Runtime. It is not an official HUST Vision Lab Android release and
is not approved for reuse in Northstar.

A source review found material correctness gaps between its README and code:

- The README describes 4-channel 64x64 VAE latents, but the UNet converter
  exports a 128-channel video tensor at 17x32x32 and says the text embedding
  input is unused/pruned from the graph.
- Its app constructs prompt token IDs from UTF-8 bytes rather than using the
  Qwen tokenizer, so the prompt encoding is not a valid Qwen2 tokenization.
- Its inference coordinator repeats/tiles a single image latent across 17
  frames and 128 channels. That is not evidence of the trained MobileI2V
  temporal-conditioning pipeline being reproduced.
- The README's model shapes, text-conditioning description and output
  assumptions do not consistently match the converter and app implementation.
- The repository has no visible LICENSE file at its root, so its own code reuse
  terms are not established by the README badge.

These issues mean the Android port's claims, model-size estimates and reported
runtime behavior must not be treated as verified. Do not copy its source,
download its generated ONNX assets, or represent it as a working Android
implementation without a reproducible end-to-end test and rights review.

## Northstar decision

- Registry ID: `mobilei2v-0-27b`.
- State: disabled; research only.
- Generation, publication and training: blocked.
- No model files are added to the APK or download catalogue.
- No cloud inference, paid GPU, hosted API or remote fallback is permitted.

## Required gates before integration

1. Obtain the exact model checkpoint and every required VAE/text-encoder asset.
2. Verify code, weights, VAE, tokenizer and text-encoder licenses separately,
   including commercial use and derivative training rights.
3. Identify the mobile demo's actual platform, device, runtime, precision,
   resolution, frame count and measured memory/latency.
4. Reproduce a baseline using the upstream code and record hashes, settings,
   output quality and peak memory.
5. Determine whether the model can be exported to a supported Android runtime
   (LiteRT, ExecuTorch or a dedicated native runtime) without changing outputs
   materially. If the upstream mobile demo uses a different runtime, document it.
6. Build an Android ARM64 proof of concept with explicit RAM/storage preflight,
   cancellation, thermal throttling and no network inference.
7. Benchmark on low-, mid- and high-memory Android devices. Record peak RAM,
   generation time, battery use, temperature and failure rate.
8. Compare temporal consistency, motion quality, identity preservation and
   artifacts against a fixed evaluation set.
9. Enable only after a human reviews the outputs and the model/asset rights.

## Alternative research: MOVD

MOVD is a separate mobile video-diffusion research project, but its published
application instructions require macOS/Xcode, Apple MLPackages and an iPhone 15
Pro or newer. It is an iOS reference, not a drop-in Android runtime. It may
inform memory scheduling and temporal token reduction, but it is not selected
for APK integration.

Source: https://github.com/eai-lab/MOVD

## Next implementation step

Build a minimal Android runtime spike around the actual MobileI2V checkpoint
and dependencies only after the gates above are resolved. Until then, Northstar
must keep the model marked as research-only and must never label deterministic
Media3 assembly as AI-generated video.
