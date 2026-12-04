# Northstar device-adaptive video model strategy

Snapshot: 2026-12-04. This is a hardware-aware selection plan, not a claim that
all listed models are already integrated or run on every device.

## Important reality: no current open neural video model runs on every device

A phone with limited RAM/storage, a CPU-only laptop, and a desktop GPU have
different compute budgets. Quantization and offloading reduce requirements but
do not make a multi-billion-parameter diffusion transformer universally
compatible. Northstar must detect hardware and select a supported mode rather
than promise that every model runs everywhere.

## Selected first candidate: Wan2.1-VACE-1.3B

Why it is the first candidate for Northstar evaluation:

- It is a smaller 1.3B-parameter Wan video model.
- VACE supports reference-to-video using reference images, which better matches
  Northstar's character-continuity requirement than a text-only generator.
- The official Wan repository documents a 480p VACE-1.3B inference path and
  accepts \`src_ref_images\`.
- The checkpoint is listed as Apache-2.0 on its model card.

Sources:
- https://github.com/Wan-Video/Wan2.1
- https://huggingface.co/Wan-AI/Wan2.1-VACE-1.3B-diffusers

**Status:** selected for adapter implementation and hardware evaluation only.
It is not yet connected to the Northstar generation endpoint, downloaded,
benchmarked, or hardware-verified. The official project does not establish
Android CPU support. We must not claim it runs on every device.

## Secondary candidate: Wan2.1-T2V-1.3B

This is a smaller text-to-video model. The official model card reports 8.19GB
of GPU VRAM for a 480p generation profile. This is a GPU memory figure, not a
promise about system RAM, and it is not an Android CPU requirement. It also
does not take a character reference image, so it is less suitable for
consistent recurring characters.

Source: https://huggingface.co/Wan-AI/Wan2.1-T2V-1.3B

## Secondary candidate: LTX-Video 2B distilled

Lightricks lists a 2B distilled model as a smaller, faster, lower-VRAM member
of its video family. The exact checkpoint's license and image-to-video workflow
must be checked before commercial enablement. Official local setup uses
PyTorch and CUDA, with Apple MPS support documented for the codebase; no
universal Android/CPU support is established.

Sources:
- https://github.com/Lightricks/LTX-Video
- https://huggingface.co/Lightricks/LTX-Video

## Not selected: Agnes Video 2.0 MoE

The currently published Agnes checkpoint is not a lightweight option: the
uploaded sparse MoE checkpoint is reported as 28.721B stored parameters and
15.299B active parameters. It also needs separate components including
T5Gemma, OmniVAE and Wan2.2-TI2V-5B. The reported pruning/speedup claims must
not be attributed to the uploaded unpruned checkpoint. It is unsuitable for
the current low-cost, no-GPU target.

Sources:
- https://github.com/AgnesAI-Labs/Agnes-Video-2.0-MoE
- https://huggingface.co/Agnes-AI/Agnes-Video-2.0-MoE

## Device profiles

| Device capability | Northstar behavior |
|---|---|
| Android phone, limited RAM, no supported accelerator | Studio, project memory, reference management, shot planning, lightweight image/frame tools, and final assembly. No claim of local diffusion video generation. |
| CPU-only laptop/desktop | Planning, encoding, inspection and assembly. Neural video inference remains opt-in experimental only if a model's actual CPU path is proven and memory is sufficient. |
| GPU with enough VRAM for selected checkpoint | Run the matching local neural worker after preflight checks, model download consent, and a measured smoke test. |
| Unsupported hardware | Explain why the model is blocked; do not silently send media to hosted services. |

## Adapter and benchmark acceptance gates

Before enabling Wan VACE or any other candidate:

1. Pin the exact repository revision and checkpoint file hashes.
2. Review model, code, tokenizer, VAE, text encoder and auxiliary component
   licenses independently.
3. Implement a provider adapter with no remote inference calls.
4. Add preflight checks for accelerator, free VRAM/RAM, disk space and runtime
   dependencies. Fail before downloading if requirements are not met.
5. Require explicit approval before downloading multi-gigabyte weights.
6. Generate a real reference-conditioned MP4 on a supported device.
7. Validate the MP4 with FFprobe and Northstar visual inspection.
8. Measure peak VRAM/RAM, generation time, thermal behavior and output quality.
9. Test identity consistency across multiple shots with a fixed character
   reference set.
10. Keep publication/training permissions disabled until exact component terms
    and dataset rights have been reviewed.

## Architecture decision

Northstar keeps one project format and multiple local runtime profiles. The
same project can move between Android and Windows using the encrypted manual
backup already implemented. Models are selected per device; project portability
does not mean the same neural model can execute on every device. No paid APIs,
hosted inference, or GPU cloud is introduced.
