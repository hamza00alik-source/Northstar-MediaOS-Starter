# Wan2.1 Android text-to-video integration

## Selected model and local runtime

Northstar integrates the **Wan2.1 T2V 1.3B** text-to-video model, not VACE.
The app uses the Q4_K_S GGUF diffusion checkpoint, UMT5-XXL Q4_K_M text
encoder and Wan2.1 VAE. The three files are downloaded separately from public
Hugging Face repositories and SHA-256 checked before an atomic install.

| Component | Size |
|---|---:|
| Wan2.1 T2V 1.3B Q4_K_S | 816,061,024 bytes |
| UMT5-XXL Q4_K_M | 3,655,145,312 bytes |
| Wan2.1 VAE | 253,815,318 bytes |
| Total | 4,725,021,654 bytes (~4.73 GB) |

Model weights are Apache-2.0 derivatives of the official Wan2.1 model. The
text encoder and VAE retain their respective upstream Apache-2.0 licensing.
See the model cards and notices:
- https://huggingface.co/off-grid-ai/Wan2.1-T2V-1.3B-GGUF
- https://huggingface.co/off-grid-ai/Video-Companions-GGUF
- https://huggingface.co/Wan-AI/Wan2.1-T2V-1.3B

## Native inference engine

The Android build compiles the MIT-licensed
[stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) source
at pinned commit `e31a86ce9110b11a98bd5990c329093244c2d1e3), with Vulkan enabled,
for Android ARM64. The executable is packaged as
`libquartz-wan.so` and launched as a local child process. It is not an
inference service and does not send prompts or media to a server.

The app uses:
- CPU for UMT5 text encoding and VAE decode
- Vulkan for the Wan diffusion transformer
- Disk-backed parameter residency and VAE tiling to reduce peak memory
- Eight sampling steps, 416×240 output, 17 frames and 8 fps for the first
  mobile profile
- Local WebM output, optionally imported into the selected Northstar project
  and then assembled/exported through the existing Android media pipeline

## Device requirements and honest limits

This is a high-end Android profile, not a universal low-end-phone model:
- Android 9 / API 28 or newer
- ARM64 (arm64-v8a)
- Vulkan-capable GPU and compatible vendor driver
- At least 12 GB physical RAM recommended
- About 6 GB free storage for the 4.73 GB pack plus staging/headroom

The upstream Wan2.1 1.3B reference model reports about 8.19 GB VRAM for its
unquantized GPU configuration. The Q4 mobile pack and split CPU/Vulkan path
reduce the requirement, but do not make it suitable for 4 GB or 6 GB phones.
Northstar therefore disables download/generation when its RAM/storage/ABI
preflight fails. Vulkan driver compatibility and thermal performance still
require testing on each device family.

The app's first profile is a short generated shot (17 frames at 8 fps), not a
20–30 second one-click finished commercial. Longer productions require multiple
generated shots and local timeline assembly.

## Verification status

Source integration includes the model pack downloader, per-file SHA-256
verification, resumable partial downloads, local process launcher, cancellation,
and project asset import. CI must successfully compile the native ARM64 Vulkan
engine and assemble the APK. A successful CI build does not replace physical
device testing: generation, Vulkan driver compatibility, peak memory, heat,
battery use and output playback must be measured on representative phones
before Northstar claims broad device support.
