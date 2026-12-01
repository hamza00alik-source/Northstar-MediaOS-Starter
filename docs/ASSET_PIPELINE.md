# Scene asset pipeline — v1.1.0

## Workflow

1. Create a product with operator-verified facts.
2. Generate a story draft and approve it.
3. Create a production job and move it to `queued`, then `preparing`.
4. Create a visual plan at `POST /visual-plans/{draft_id}`. This step is local and makes no provider calls.
5. If a provider has separately been cleared, request `POST /jobs/{job_id}/generate-images` with `confirm_external_generation: true`.
6. The endpoint verifies job state, product match, draft approval, duplicate-generation protection, and Cloudflare's local fail-closed configuration.
7. Each returned image is decoded and checked for supported format, dimensions, size and integrity, then written atomically under `MEDIAOS_ASSET_DIR` (default `mediaos_assets`) and registered in SQLite with shot number, dimensions and SHA-256 checksum.
8. Generated assets are always created with pending approval, unreviewed rights, publication disabled, and training disabled.
9. Inspect every image. Approve it only after separately confirming visual suitability and publication rights through `PATCH /assets/{asset_id}/approval`.
10. Once every scene image is approved, the existing FFmpeg render endpoint can assemble the video for review.

## API examples

Prepare prompts only:

```http
POST /visual-plans/{draft_id}
Content-Type: application/json

{"visual_style":"Premium documentary product photography"}
```

Request external generation (will return 403 until all provider gates are enabled):

```http
POST /jobs/{job_id}/generate-images
Content-Type: application/json

{
  "story_draft_id": "APPROVED_DRAFT_UUID",
  "confirm_external_generation": true
}
```

Approve one image only after rights review:

```http
PATCH /assets/{asset_id}/approval
Content-Type: application/json

{
  "decision": "approved",
  "rights_reviewed": true,
  "publication_allowed": true
}
```

## Provider gates

The Cloudflare adapter requires the account ID, API token, provider-enabled flag, confirmed Workers Free plan, reviewed hosted-service terms, and explicit user approval. See `docs/CLOUDFLARE_ADAPTER.md`.

These environment flags are assertions, not proof of account status. No credentials should be committed. No provider request is made when a gate is missing. The generation route requires an explicit per-request confirmation too.

## Failure and recovery

- The pipeline stops at the first provider error; it does not automatically retry.
- Each successfully generated scene is written and registered immediately.
- If a later scene fails, prior scene files and records remain available through `GET /assets?job_id={job_id}`.
- Regeneration is blocked while any image asset already exists for that job/draft, preventing accidental duplicate spend.
- The pipeline performs technical image QA (PNG/JPEG/WebP decoding, dimensions, size limits and checksum). It does not assess aesthetics, factual accuracy, product authenticity, or suitability; human visual review and rights approval remain mandatory.
- `POST /assets/{asset_id}/quality-check` rechecks a locally stored image and persists the technical report. Files must be inside `MEDIAOS_ASSET_DIR`.
- The render endpoint and orchestration gate require every scene image to have passed technical QA as well as separate publication-rights approval.
- Asset storage is local filesystem storage. Backups, retention policy and cleanup tooling are not yet implemented.

## Current limits

- No live provider request was made while implementing this milestone.
- Cloudflare generation remains disabled by default.
- No daily-neuron counter or automatic billing-plan verification exists; therefore this must not be enabled until the account is independently confirmed to be Workers Free and the applicable terms are reviewed.
- The API has no authentication. Run only in a trusted local environment and never expose it publicly.
- The renderer creates still-image motion graphics, not genuine AI-generated video.
