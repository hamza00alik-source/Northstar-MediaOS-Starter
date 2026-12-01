# Agnes video integration — MediaOS v1.4.0

MediaOS has two explicit video workflows over the separately running Agnes local service.

## Recommended workflow: narrated manuscript
1. Create a production run: `POST /orchestration/runs`.
2. Approve the Northstar story: `PATCH /story-engine/drafts/{draft_id}/approval`.
3. Advance the local run: `POST /orchestration/runs/{run_id}/advance`.
4. Submit the exact approved script: `POST /orchestration/runs/{run_id}/submit-narrated-video` with `{"confirm_external_generation":true,"segment_duration_seconds":8,"voice":"en-US-AriaNeural"}`.
5. Start automatic local polling: `POST /orchestration/runs/{run_id}/start-video-worker`. The worker polls Agnes and downloads the completed MP4.
6. Read run state: `GET /orchestration/runs/{run_id}`; or poll manually with `POST /orchestration/runs/{run_id}/poll-video`.
7. Download the final MP4: `GET /orchestration/runs/{run_id}/video`.

The manuscript endpoint accepts the Northstar script as `manuscript_text`, requests Agnes scene generation, synthesized narration and subtitles, and uses a 3:4 canvas (768×1024). Segment duration is 5, 6, 8, 10 or 12 seconds. The generated total duration depends on Agnes' segmentation and TTS timing. The selected voice must be supported by the Agnes service.

## Alternative workflow: per-scene clips
Use `POST /orchestration/runs/{run_id}/submit-video` with `{"confirm_external_generation":true}`. MediaOS submits each Northstar visual prompt as an individual 720P clip, persists each Agnes task ID, and later concatenates downloaded clips using local FFmpeg. Script captions are written to SRT and burned into the MP4. This path intentionally removes source audio and does not synthesize narration. Agnes clip durations are rounded to its supported 4/5/6/8/10/12-second choices.

## Polling and recovery
- Task IDs and local clip paths are persisted in SQLite.
- The background poller runs inside the MediaOS process; default interval is 15 seconds and maximum wait is 60 minutes.
- If MediaOS restarts, start the worker again or poll manually. Task IDs remain stored.
- Failed generation tasks are not automatically resubmitted. A partial scene submission can be resumed by explicitly calling the submit endpoint again; completed tasks are skipped.
- Polling and download errors do not erase task IDs. The user can retry polling.
- The worker is in-process, not a separate durable queue service; process restarts stop active polling but not the remote Agnes tasks.

## Output and rights
The final MP4 is registered as an unreviewed asset. Creative review and publication-rights review are required before any use. Nothing is published automatically. Training permission is separate and remains false.

## Safety gates
All flags default to false:
```text
MEDIAOS_AGNES_BASE_URL=http://127.0.0.1:8765
MEDIAOS_AGNES_ENABLED=true
MEDIAOS_AGNES_TERMS_REVIEWED=true
MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED=true
MEDIAOS_AGNES_USER_APPROVED=true

MEDIAOS_AGNES_TTS_ENABLED=true
MEDIAOS_AGNES_TTS_TERMS_REVIEWED=true
MEDIAOS_AGNES_TTS_COMMERCIAL_USE_ALLOWED=true
```
The submission endpoint also requires explicit `confirm_external_generation=true`. Do not set these flags until current upstream video-model and TTS-service terms, output ownership and commercial publication rights have been independently reviewed. Agnes application-code MIT licensing does not itself establish model-output or TTS-output rights.

Agnes must listen on loopback. MediaOS does not store Agnes API keys. The MediaOS API has no authentication and must remain local/trusted only.
