# Agnes video adapter integration

MediaOS includes a fail-closed adapter for the documented local Agnes service API.

## Architecture
- Agnes runs separately and listens on loopback (default `http://127.0.0.1:8765`).
- Agnes retains its own API key; MediaOS does not request or store it.
- MediaOS calls the documented `POST /api/tasks/simple`, `GET /api/tasks/{task_id}` and `GET /api/video/{task_id}` endpoints.
- The adapter supports one text-to-video clip per task (4/5/6/8/10/12 seconds, 720P, 16:9). It is not yet a complete multi-scene job runner or async queue integration.
- No calls are made during startup, health checks, planning, story generation or tests.

## Enablement gates
All flags default to false. The adapter refuses non-loopback URLs to prevent remote endpoint/SSRF use.

```text
MEDIAOS_AGNES_BASE_URL=http://127.0.0.1:8765
MEDIAOS_AGNES_ENABLED=true
MEDIAOS_AGNES_TERMS_REVIEWED=true
MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED=true
MEDIAOS_AGNES_USER_APPROVED=true
```

Do not set the approval flags until the current Agnes upstream model and hosted-service terms have been read and commercial output rights have been confirmed. The MIT license for Agnes application code does not itself grant rights to upstream model outputs. Free availability is not a commercial-use guarantee.

## Current limitation
This adapter is a tested HTTP client only. The full MediaOS production-run scheduler, persisted per-shot task state, polling worker, MP4 concatenation and failure recovery are not yet connected to it. It must not be represented as an active end-to-end video generator until those pieces are implemented and a live task is successfully tested with explicit approval.
