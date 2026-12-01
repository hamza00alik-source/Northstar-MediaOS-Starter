# Northstar — MediaOS + Research Lab

**Northstar is an internal working name only; public brand clearance is pending.**

An independent AI-native media and technology venture with two separated divisions:
- **Studios:** commercial media production and distribution.
- **Research:** model evaluation, dataset governance, fine-tuning experiments and future proprietary model development.

MediaOS uses replaceable model providers and does not claim to own a video foundation model. Paid inference, GPU rentals, publishing, contracts and external commitments require explicit approval.

## Current milestone
MediaOS v0.5.0 includes a deterministic story-drafting engine that uses only user-entered verified product facts. It creates hooks, short scripts and timed three-shot storyboards, checks draft similarity and saves outputs to local SQLite. It makes no external AI/API calls and does not generate video.

## Local setup
Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn mediaos.api:app --reload
```

Open http://127.0.0.1:8000/docs. Run tests with `pytest`.

The database defaults to `mediaos.db`; set `MEDIAOS_DB_PATH` to select another local path. No hosted database is provisioned.

## Main API resources
- `/products` — product knowledge and verified facts
- `/campaigns` — campaign planning
- `/stories` — manually entered story ideas
- `/story-engine/generate` — generate saved script/storyboard drafts
- `/story-engine/drafts` — list generated drafts, optionally filtered by product_id
- `/jobs` — production job records
- `/providers/{provider_id}/check` — cost, terms and commercial-rights policy gate

## Story engine limitations
The current engine is template-based, not a trained or generative language model. Similarity checking is a lightweight text heuristic, not semantic duplicate detection. It will return fewer drafts when its finite angle library finds no sufficiently distinct option. Product facts must be supplied and verified by an operator; the engine must not invent claims.

## Principles
1. Provider-independent generation.
2. No silent paid usage.
3. Human approval before publishing or external commitments.
4. Rights and provenance recorded for assets and datasets.
5. Production remains operational while research models are offline.
6. No stock footage in the initial content strategy.

Authentication, multi-user access, schema migrations, model integrations, actual video rendering, and deployment remain unimplemented. No provider credentials, paid services, GPU infrastructure or public publishing are configured.


## Production preparation and approvals (v0.4.0)
- Drafts can be explicitly approved or rejected through `PATCH /story-engine/drafts/{draft_id}/approval`.
- Assets and their provenance are registered through `/assets`; publication and training rights remain separate fields.
- Jobs use validated lifecycle transitions through `POST /jobs/{job_id}/transition` and retain an append-only event history at `GET /jobs/{job_id}/events`.
- A job cannot enter review while any registered asset is pending or rejected. Human approval is still required; no publishing or external generation is triggered by approval.

This is production preparation, not a rendering worker. It does not yet create image/video files, call TTS, or publish content. Authentication and multi-user authorization remain future requirements before exposing the API publicly.


## Local visual rendering (v0.5.0)
- `POST /jobs/{job_id}/render` assembles one approved local image per storyboard shot into an MP4 using FFmpeg.
- The endpoint requires an approved story draft, a job in `preparing`, and image/audio files registered as assets with approved provenance and publication permission.
- A synchronized SRT subtitle sidecar is exported. Optional narration audio is included when supplied and rights-approved.
- Default output is vertical 1080×1920; output dimensions can be adjusted within API limits.

This renderer creates a still-image motion-graphics/slideshow video. It is not AI video generation and does not create original images. FFmpeg with H.264 encoding support must be installed on the machine running MediaOS. The API has no authentication yet and must only be run in a trusted local environment; do not expose it publicly.
