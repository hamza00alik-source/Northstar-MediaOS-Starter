# Northstar Engine Registry and Router

## Purpose

The registry separates engine discovery from engine execution. It records capabilities and constraints, then produces a deterministic routing decision with explicit rejection reasons. It does not download models, invoke APIs, launch workflows, or make purchases.

## Engine metadata

Each profile records:
- runtime class: local, hosted, or workflow host
- modalities: text-to-video, image-to-video, text-to-image, video-to-video
- installation/availability state
- exact revision identifier (must be pinned before execution)
- license review state and human-readable review note
- GPU, RAM and VRAM requirements
- clip duration and resolution limits
- reference-image and seed support
- whether processing leaves the device and whether cost may apply

## Routing rules

A candidate is eligible only when:
1. It is marked installed (not merely listed as a candidate).
2. Its license is marked reviewed for the intended use.
3. It supports the requested modality, clip duration, dimensions, references and seed requirements.
4. The declared hardware requirements are satisfied by known device capabilities.
5. Offline-only mode is not violated.
6. Hosted processing has job-specific external-processing approval.
7. Any possible usage cost has job-specific cost approval.

Eligible engines are ordered local-first, then workflow-host, then hosted. The router returns all eligible IDs, the selected ID (if any), and rejection reasons for every excluded engine. This is a deterministic policy decision, not a performance benchmark.

## Initial candidate catalogue

The seed catalogue contains Agnes hosted video, Wan 2.2 local, and ComfyUI workflow candidates. All three are deliberately marked `candidate_only` and `review_required`. Their model limits and licenses are not asserted as verified facts by the catalogue. Before changing an entry to installed/reviewed, pin the exact model/checkpoint, inspect current provider terms and model license, verify hardware requirements, and run a controlled test.

The Wan and ComfyUI RAM/VRAM values are conservative screening thresholds for routing, not guarantees that generation will succeed. Ordinary CPU-only Android hardware will therefore not be routed to these GPU candidates.

## Current limitations

- No concrete inference adapter is registered by this module.
- No provider API or model download is called.
- Device capability discovery is not automatic; the caller supplies a DeviceProfile.
- A hosted provider may change availability or limits; profiles must be refreshed and verified.
- License review is a human governance flag, not legal advice or a license parser.
- A route decision does not guarantee quality, speed, or successful generation.
