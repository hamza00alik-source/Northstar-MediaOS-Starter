# Visual inspection and recovery — v1.2.0

## Inspection layers
1. Technical validation: safe decode, allowed image format, still-image frame count, dimensions, byte-size limit and SHA-256.
2. Visual-signal inspection: resized grayscale luminance, contrast, histogram entropy, edge density and aspect ratio produce conservative flags.
3. Human review: operator checks subject correctness, composition, continuity, text artifacts, brand safety, factual accuracy and suitability.
4. Rights review: publication and training permissions remain separate.

## Interpretation
Flags such as almost_entirely_dark, low_contrast_or_near_uniform, very_low_visual_detail, extreme_aspect_ratio and very_few_detected_edges are triage hints only. They are not a model confidence score and do not automatically reject an asset. An image with no flags may still be poor or wrong.

## Recovery
generate_scene_assets(..., completed_shot_numbers={...}) skips already completed shot numbers and generates only missing storyboard scenes. The caller must load completed numbers from persisted asset records and verify their files and checksums before passing them. The function stops on the first provider error and does not retry or regenerate completed scenes.

## Safety
No live provider is enabled by this milestone. No generation calls, paid requests, publishing, deployment or external commitments were made. The API remains local-only and unauthenticated.
