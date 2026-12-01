# Agnes video integration — MediaOS v1.3.0

MediaOS now has a persisted multi-scene workflow over the Agnes local HTTP API.

## Workflow
1. Create a production run: `POST /orchestration/runs`.
2. Approve the story: `PATCH /story-engine/drafts/{draft_id}/approval`.
3. Advance the local run: `POST /orchestration/runs/{run_id}/advance`.
4. Submit all missing scene clips: `POST /orchestration/runs/{run_id}/submit-video` with `{"confirm_external_generation":true}`.
5. Poll and retrieve finished clips: `POST /orchestration/runs/{run_id}/poll-video`. Repeat while the response says `in_progress`.
6. Download the assembled MP4: `GET /orchestration/runs/{run_id}/video`.

The workflow persists Agnes task IDs and local clip paths in the SQLite production run. It submits missing scenes only, preserves completed tasks after partial submission failure, and does not automatically regenerate a failed video task. Agnes clip durations are rounded to its supported 4/5/6/8/10/12-second choices. The actual assembled duration can therefore differ slightly from the original target.

## Output and limitations
- Video clips are concatenated and normalized with local FFmpeg.
- Script captions are written to an SRT sidecar and burned into the assembled MP4.
- No synthesized narration is added yet; the current assembly intentionally removes source audio tracks.
- The final video is registered as an unreviewed asset. Rights and creative review are still required. Nothing is published automatically.
- This is a synchronous polling API, not a background worker. The caller must invoke the poll endpoint again while tasks are pending.

## Safety gates
All flags default to false:
```text
MEDIAOS_AGNES_BASE_URL=http://127.0.0.1:8765
MEDIAOS_AGNES_ENABLED=true
MEDIAOS_AGNES_TERMS_REVIEWED=true
MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED=true
MEDIAOS_AGNES_USER_APPROVED=true
```
The run submission endpoint also requires explicit `confirm_external_generation=true`. Do not set the environment flags until the current upstream model and hosted-service terms have been reviewed and commercial publication permission is confirmed. Agnes application-code MIT licensing does not itself establish model-output rights.

Agnes must listen on loopback. MediaOS does not store Agnes API keys. The MediaOS API has no authentication and must remain local/trusted only.
