# Northstar — MediaOS + Research Lab

**Northstar is an internal working name only; public brand clearance is pending.**

An independent AI-native media and technology venture with two separated divisions:
- **Studios:** commercial media production and distribution.
- **Research:** model evaluation, dataset governance, fine-tuning experiments and future proprietary model development.

MediaOS uses replaceable model providers and does not claim to own a video foundation model. Paid inference, GPU rentals, publishing, contracts and external commitments require explicit approval.

## Current milestone — v1.1.0
MediaOS includes local storyboard-to-visual-prompt planning and a guarded Cloudflare Workers AI / FLUX.1 schnell image adapter. The adapter is implemented but disabled by default, not exposed through a public API route, and cannot send requests unless credentials, free-plan confirmation, hosted-service terms approval, provider enablement and explicit user approval are all present. No live provider request was made. See `docs/PROVIDER_EVALUATION.md` and `docs/CLOUDFLARE_ADAPTER.md`.

The provider catalog continues to report no enabled generation provider. The Cloudflare adapter is integration code only; it does not establish that the account is free, that commercial rights are cleared, or that generation is available.

## Production orchestration — v1.1.0
- `POST /orchestration/runs` creates one local story draft, its production job and a complete visual prompt plan from a product brief.
- The run pauses for human story approval. After approval, advancing moves it to the scene-asset stage; it does not call an image provider.
- The run reaches `ready_to_render` only when exactly one image file per storyboard scene is registered and each image has explicit publication-rights approval.
- `GET /orchestration/runs` and `GET /orchestration/runs/{run_id}` expose persisted progress; `POST /orchestration/runs/{run_id}/advance` checks gates and advances local states only.
- No automatic generation, rendering, publishing, paid usage or network calls occur through the orchestration endpoints.

## Asset quality assurance — v1.1.0
- Generated images are fully decoded and checked for PNG/JPEG/WebP format, single-frame still image, dimensions (256–8192 px per side) and a 25 MB size cap.
- SHA-256, byte size, dimensions and shot number are persisted with each asset.
- Manually registered images can be checked with `POST /assets/{asset_id}/quality-check`; the file must be stored inside `MEDIAOS_ASSET_DIR`.
- The dashboard exposes the technical QA action and displays the image metadata.
- Orchestration and rendering require a one-to-one scene/shot mapping and successful technical QA.
- Technical QA does not judge composition, visual quality, product authenticity, factual accuracy or rights. Human inspection and rights approval remain separate mandatory steps.

## Local setup
Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn mediaos.api:app --reload
```

Open http://127.0.0.1:8000/dashboard for the mobile-first production workspace, or http://127.0.0.1:8000/docs for the API reference. Run tests with `pytest`.

The database defaults to `mediaos.db`; set `MEDIAOS_DB_PATH` to select another local path. No hosted database is provisioned.

## Main API resources
- `/products` — product knowledge and verified facts
- `/campaigns` — campaign planning
- `/stories` — manually entered story ideas
- `/story-engine/generate` — generate saved script/storyboard drafts
- `/story-engine/drafts` — list generated drafts, optionally filtered by product_id
- `/visual-plans/{draft_id}` — create scene-by-scene image prompts and continuity guidance
- `/jobs/{job_id}/generate-images` — gated scene image generation; disabled until provider approval
- `/assets/{asset_id}/quality-check` — technical image decoding, size, dimensions and checksum
- `/assets/{asset_id}/approval` — explicit image-asset and publication-rights review
- `/providers` — list provider candidates (currently none enabled)
- `/providers/{provider_id}/check` — cost, terms and commercial-rights policy gate
- `/jobs` and `/assets` — production workflow and asset provenance
- `/orchestration/runs` — persisted end-to-end production plans and human approval gates

## Story engine limitations
The current engine is template-based, not a trained or generative language model. Similarity checking is a lightweight text heuristic, not semantic duplicate detection. It will return fewer drafts when its finite angle library finds no sufficiently distinct option. Product facts must be supplied and verified by an operator; the engine must not invent claims.

## Visual planning limitations
Visual prompts are deterministic instructions derived from the storyboard. They do not guarantee visual consistency, generate images, verify product appearance, or replace a rights review.

## Provider safety
- Cloudflare adapter code uses the fixed FLUX.1 schnell model endpoint and standard-library HTTP.
- It is not wired to an API route or background worker.
- Missing any approval gate blocks before the network call.
- Do not put credentials in source code, commits, screenshots or logs.
- A local environment flag is an operator assertion, not independent proof of billing status.
- The Workers Free plan and applicable terms must be checked in the account dashboard before any real use.
- The adapter does not retry, fail over, or automatically spend money.
- Tests mock the HTTP response; they do not prove live availability, image quality, quota consumption or commercial rights.

## Mobile production dashboard — v1.0.0
- A local dashboard is served at `/dashboard`; the root endpoint links to the dashboard and API docs.
- Product creation, verified-fact entry, story generation, draft approval, job creation and basic job progression are available in the UI.
- Assets are listed with provenance state and an explicit publication-rights approval action. Only use that action after independently verifying the asset rights.
- The dashboard is same-origin and uses the existing API; it introduces no hosted service, external JavaScript dependency or automatic publishing.
- This is a single-operator local interface, not a secure multi-user product. The API still has no authentication and must not be exposed to the public internet.

## Principles
1. Provider-independent generation.
2. No silent paid usage.
3. Human approval before publishing or external commitments.
4. Rights and provenance recorded for assets and datasets.
5. Production remains operational while research models are offline.
6. No stock footage in the initial content strategy.

Authentication, multi-user access, schema migrations, live model integration, actual AI video generation, perceptual visual QA, and deployment remain unimplemented. No provider credentials, paid services, GPU infrastructure or public publishing are configured.

## Production preparation and approvals
- Drafts can be explicitly approved or rejected through `PATCH /story-engine/drafts/{draft_id}/approval`.
- Assets and their provenance are registered through `/assets`; publication and training rights remain separate fields.
- Jobs use validated lifecycle transitions through `POST /jobs/{job_id}/transition` and retain an event history at `GET /jobs/{job_id}/events`.
- A job cannot enter review while any registered asset is pending or rejected.

## Automated video finishing — v0.8.0
- `POST /jobs/{job_id}/render` assembles one approved local image per storyboard shot into an MP4 using FFmpeg.
- Default `motion_mode=ken_burns` applies restrained automated camera movement to each still; choose `static` for no motion.
- Optional registered narration is normalized to 48 kHz, padded/trimmed to story duration, and given short fade-in/fade-out transitions.
- A synchronized SRT subtitle sidecar is exported automatically. Subtitles are not burned into the video in this milestone.
- The response includes basic file/sidecar checks, not a full perceptual or codec-level quality audit.
- This creates a still-image motion-graphics/slideshow video, not AI-generated video. FFmpeg with H.264 encoding support must be installed locally.
- No TTS provider is activated; narration must be supplied as a locally available, rights-cleared audio file.

The API has no authentication yet and must only be run in a trusted local environment; do not expose it publicly.
