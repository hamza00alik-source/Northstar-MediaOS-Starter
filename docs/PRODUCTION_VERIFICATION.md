# Production verification status

**Current status: integration mechanics are covered by a local simulated HTTP contract test; real AI production is not yet verified.**

## Automated local contract test

`tests/test_video_end_to_end_contract.py` starts a temporary Agnes-compatible HTTP server bound to `127.0.0.1` and exercises the real MediaOS `AgnesVideoClient` through the FastAPI production endpoints.

The test verifies:

1. A product brief with supplied verified facts creates a story and production run.
2. The story approval gate must be passed before submission.
3. MediaOS submits the approved manuscript as multipart form data with narration and subtitle flags enabled.
4. The persisted provider task ID is polled through the actual HTTP adapter.
5. A completed task's MP4-shaped response is downloaded and stored.
6. The output is registered once with a SHA-256 digest.
7. The output remains pending human creative and rights review; publication and training permissions remain false.
8. Repeated polling does not create a duplicate asset.

This is a contract/integration test only. The local server returns a deliberately fake MP4-shaped byte payload. It does not contain decodable frames, synthesized speech, subtitles or AI-generated scenes. Passing this test proves request/response wiring and state handling, not media quality, real Agnes compatibility beyond the tested contract, commercial rights or successful external generation.

## Automated technical video probe

Completed narrated videos and assembled silent-scene videos now pass through `mediaos/video_quality.py`. When FFprobe is available, MediaOS records whether the container can be probed, whether a video stream exists, duration, dimensions, codec, frame rate and audio-stream presence. The narrated workflow expects audio; the silent-scene workflow expects no audio. A missing FFprobe binary is reported as `unavailable`, never as a pass. A failed probe does not mean the creative review is complete, and a passing probe does not establish semantic quality, subtitle accuracy, synchronization, rights or commercial eligibility.

Tests cover missing FFprobe, an invalid container, valid stream metadata and missing expected audio.

## Real production acceptance gate

A real first production cycle is accepted only after all of the following are independently observed:

- The current Agnes application and upstream model/TTS terms have been reviewed for the intended commercial use and target territories.
- The user explicitly authorizes a real external generation run; provider and TTS gates remain disabled until then.
- A real task is submitted and its persisted task ID is recovered by MediaOS.
- The real completed MP4 is downloaded and independently decoded/probed (for example with FFprobe), with duration, dimensions, frame rate, video codec and audio stream recorded.
- Human review confirms the visuals match the approved product brief, narration is intelligible and synchronized, subtitles are accurate, and no unsupported claims, labels, logos or certifications appear.
- Output provenance and publication rights are separately reviewed. No automatic publishing or model-training use is permitted by this test.

## Remaining blockers

- No live Agnes service is configured in this repository environment.
- No Agnes API key, upstream service terms approval or real generation authorization is configured.
- No genuine video output has been generated or inspected as part of this verification.
- The MediaOS API has no authentication and must remain in a trusted local environment; do not expose it publicly.

## Run the local contract test

```bash
pip install -e ".[dev]"
pytest -q tests/test_video_end_to_end_contract.py
```
