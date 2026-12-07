# Visual inspection and recovery — v1.3.0

## Inspection layers
1. Technical validation: safe decode, allowed image format, still-image frame count, dimensions, byte-size limit and SHA-256.
2. Image visual-signal inspection: resized grayscale luminance, contrast, histogram entropy, edge density and aspect ratio produce conservative flags.
3. Video visual-signal inspection: `mediaos/video_inspection.py` samples 2–32 frames across a video using FFmpeg/FFprobe, computes luminance, contrast, entropy, edge density and a coarse 64-bit average hash, and flags near-black, flat, low-detail or repeated sampled frames.
4. Human review: operator checks subject correctness, composition, continuity, text artifacts, brand safety, factual accuracy and suitability.
5. Rights review: publication and training permissions remain separate.

## Interpretation
Visual flags are triage hints only. Average-hash similarity is not character recognition and can flag intentional static shots. A clean report does not prove visual quality, character identity, semantic continuity, factual accuracy or publication rights. The video sampler does not use a neural vision model and does not automatically approve or reject publication.

Example:
```python
from mediaos.video_inspection import inspect_video_visuals

report = inspect_video_visuals("finished.mp4", sample_count=8)
print(report["quality_status"], report["flags"])
```

## Recovery
`generate_scene_assets(..., completed_shot_numbers={...})` skips already completed shot numbers and generates only missing storyboard scenes. The caller must load completed numbers from persisted asset records and verify their files and checksums before passing them. The function stops on the first provider error and does not retry or regenerate completed scenes.

## Safety
No live provider is enabled by this milestone. No generation calls, paid requests, publishing, deployment or external commitments were made. The API remains local-only and unauthenticated. The seven Northstar completion areas and their evidence gates are tracked in [NORTHSTAR_SEVEN_COMPLETION_PLAN.md](NORTHSTAR_SEVEN_COMPLETION_PLAN.md).
