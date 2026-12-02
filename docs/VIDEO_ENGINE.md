# Northstar Video Engine — current implementation

## Product priority

Northstar is a video-first media company. Video production is the core product;
business administration and model research are supporting systems. The engine
must turn an approved brief into a coherent, technically valid, reviewable
finished video while preserving source provenance and approval gates.

## Implemented production path

1. A product brief and verified facts create a deterministic story draft.
2. A human approves the story before production advances.
3. MediaOS creates a visual plan and can submit either scene-level clips or a
   narrated manuscript through the separately gated Agnes local adapter.
4. Provider task identifiers and scene state are persisted so polling can resume.
5. Scene-level completed clips are normalized to one output profile and
   concatenated by FFmpeg; timed script captions can be burned in and retained
   as an SRT sidecar.
6. FFprobe checks the final container, video stream, duration, dimensions,
   frame rate, codec and expected audio presence when available.
7. The resulting asset remains pending creative and rights review. Technical
   validation does not grant publication or training permission.

## Timeline normalizer

mediaos/video_assembly.py no longer relies on the concat demuxer receiving
identical source formats. It builds an FFmpeg filter graph that normalizes every
clip to the same output dimensions, frame rate, sample aspect ratio and pixel
format before concatenation.

Defaults are portrait 1080x1920 at 30 fps. The contain fit mode preserves the
whole source image and pads the canvas; cover fills the canvas and center
crops. Width and height must be positive even numbers, and frame rate is
restricted to 1–60 fps. Scene-clip assembly can now attach one operator-approved,
rights-approved audio asset (for example, a final narration/music mix). The
pipeline verifies its registered SHA-256 and byte size before use, pads the
audio to the video duration, and encodes AAC. It refuses ambiguous selection
when multiple approved audio assets are attached. Generated clip audio is
still not automatically retained or mixed.

## What this does not mean

- The normalizer edits supplied footage; it is not an AI video model.
- The local contract tests use synthetic MP4-shaped bytes and do not prove
  genuine video generation or visual quality.
- No live Agnes task, TTS request, paid inference or hosted-provider call is
  enabled by this code change.
- FFprobe is technical QA only. It cannot judge story quality, scene continuity,
  factual accuracy, narration quality, rights or suitability for publication.
- Human creative and rights review remain mandatory.

## Verification

The automated test suite covers subtitle timing, missing inputs, output profile
normalization, mixed source dimensions/frame rates in the generated filter graph,
invalid output profiles and subtitle burn-in command construction. CI is the
source of truth for whether the latest code commit passes those tests.

## Next video-engine work

1. Real media fixture tests using short, locally generated clips when FFmpeg is
   available in CI.
2. Audio loudness normalization, narration/music ducking, and fade controls.
3. Scene-level transition and pacing controls, followed by visual continuity QA.
4. A provider-independent generation interface and model adapters, each with
   separate rights, cost and explicit-approval gates.
5. A complete real 20–30 second portfolio video, only after a provider is
   approved and its output is inspected by a human.
