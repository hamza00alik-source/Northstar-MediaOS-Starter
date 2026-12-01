# Northstar — MediaOS + Research Lab

**Northstar is an internal working name only; public brand clearance is pending.**

An independent AI-native media and technology venture with two separated divisions:
- **Studios:** commercial media production and distribution.
- **Research:** model evaluation, dataset governance, fine-tuning experiments and future proprietary model development.

MediaOS uses replaceable model providers and does not claim to own a video foundation model. Paid inference, GPU rentals, publishing, contracts and external commitments require explicit approval.

## Current milestone — v0.6.1
MediaOS now includes local storyboard-to-visual-prompt planning. It turns each storyboard shot into an image-generation prompt with negative prompts and a continuity guide, using only the supplied story context and source fact. This is prompt preparation only: no images are generated and no external model/API is called.

The image-provider adapter contract is defined. `GET /providers` now lists Cloudflare Workers AI / FLUX.1 schnell as an evaluation candidate only; it remains blocked and cannot generate images until hosted-service terms, commercial rights, account billing and hard quota behavior are verified. See `docs/PROVIDER_EVALUATION.md`.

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
- `/visual-plans/{draft_id}` — create scene-by-scene image prompts and continuity guidance
- `/providers` — list currently verified generation providers (currently none)
- `/providers/{provider_id}/check` — cost, terms and commercial-rights policy gate
- `/jobs` and `/assets` — production workflow and asset provenance

## Story engine limitations
The current engine is template-based, not a trained or generative language model. Similarity checking is a lightweight text heuristic, not semantic duplicate detection. It will return fewer drafts when its finite angle library finds no sufficiently distinct option. Product facts must be supplied and verified by an operator; the engine must not invent claims.

## Visual planning limitations
Visual prompts are deterministic instructions derived from the storyboard. They do not guarantee visual consistency, generate images, verify product appearance, or replace a rights review. Image generation remains disabled until a provider's current pricing, terms, commercial permissions and technical behavior have been verified.

## Principles
1. Provider-independent generation.
2. No silent paid usage.
3. Human approval before publishing or external commitments.
4. Rights and provenance recorded for assets and datasets.
5. Production remains operational while research models are offline.
6. No stock footage in the initial content strategy.

Authentication, multi-user access, schema migrations, model integrations, actual AI image/video generation, and deployment remain unimplemented. No provider credentials, paid services, GPU infrastructure or public publishing are configured.

## Production preparation and approvals
- Drafts can be explicitly approved or rejected through `PATCH /story-engine/drafts/{draft_id}/approval`.
- Assets and their provenance are registered through `/assets`; publication and training rights remain separate fields.
- Jobs use validated lifecycle transitions through `POST /jobs/{job_id}/transition` and retain an event history at `GET /jobs/{job_id}/events`.
- A job cannot enter review while any registered asset is pending or rejected.

## Local visual rendering
- `POST /jobs/{job_id}/render` assembles one approved local image per storyboard shot into an MP4 using FFmpeg.
- The endpoint requires an approved story draft, a job in `preparing`, and image/audio files registered as assets with approved provenance and publication permission.
- A synchronized SRT subtitle sidecar is exported. Optional narration audio is included when supplied and rights-approved.
- This creates a still-image motion-graphics/slideshow video, not AI-generated video. FFmpeg with H.264 encoding support must be installed locally.

The API has no authentication yet and must only be run in a trusted local environment; do not expose it publicly.
