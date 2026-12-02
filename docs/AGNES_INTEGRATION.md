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

## Runtime compatibility note

The upstream setup guide lists Python 3.10+ and FFmpeg for manual installation; its FAQ lists Linux, macOS and Windows. Android/Termux is not listed as a supported platform and has not been tested by Northstar. Do not assume the local Agnes service and MediaOS can run reliably on an Android phone. Agnes model inference is described by the upstream project as cloud-based, so a local GPU is not required, but a supported host still needs to run the local service and MediaOS process.

For this project, the remaining deployment decision is therefore a supported runtime host. No cloud host, paid service or public tunnel has been configured. The local-only MediaOS-to-Agnes connection remains deliberate; do not expose the unauthenticated MediaOS API or Agnes service to the public internet.

## Polling and recovery
- Task IDs and local clip paths are persisted in SQLite.
- The background poller runs inside the MediaOS process; default interval is 15 seconds and maximum wait is 60 minutes.
- If MediaOS restarts, start the worker again or poll manually. Task IDs remain stored.
- Failed generation tasks are not automatically resubmitted. A partial scene submission can be resumed by explicitly calling the submit endpoint again; completed tasks are skipped.
- Polling and download errors do not erase task IDs. The user can retry polling.
- The worker is in-process, not a separate durable queue service; process restarts stop active polling but not the remote Agnes tasks.

## Output and rights
The final MP4 is registered as an unreviewed asset. Creative review and publication-rights review are required before any use. Nothing is published automatically. Training permission is separate and remains false.

## Provider terms and commercial-use status (checked 2026-12-02)

The Agnes Video Generator repository describes its own application code as MIT-licensed, but its public FAQ explicitly says commercial use depends on the upstream model terms. The app licence therefore does not grant Northstar commercial rights to Agnes model or TTS outputs. The project documentation also advertises free access for some model paths, but promotions, model availability and limits can change; confirm the selected model and billing state in the Agnes Platform console immediately before any run.

Official references:
- [Agnes Video Generator repository](https://github.com/lcy362/agnes-video-generator)
- [Agnes Video Generator FAQ — commercial use and system requirements](https://github.com/lcy362/agnes-video-generator/wiki/FAQ)
- [Agnes AI official website](https://agnes-ai.com/)
- [Agnes AI Terms of Service](https://agnes-ai.com/terms)
- [Agnes AI Privacy Policy](https://agnes-ai.com/privacy)

**Northstar status: unresolved / not approved.** The current upstream terms, output ownership/licence, data retention and model-improvement rights have not been verified against a live account or accepted by the user. Do not set the provider or TTS gates until this review is completed. Do not send confidential customer or supplier material through the free hosted service before its data-handling terms are understood.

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
