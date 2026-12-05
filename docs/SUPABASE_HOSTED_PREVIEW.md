# Northstar hosted preview — current state

Last updated: 2026-12-05

## Hosted app

- Cloudflare Pages project: `northstar-mediaos`
- App URL: https://northstar-mediaos.pages.dev
- Frontend source: `cloudflare-pages/`
- Backend: Supabase project `myqznpyissltfkbhinzr` (region `ap-south-1`)
- Video API: Supabase Edge Function `northstar-agnes-video`, JWT verification enabled (deployed version 13 at last verification).
- Source branch: `feature/northstar-web-app`
- Pull request #2 remains open and unmerged. The long-form foundation PR #1 also remains open and unmerged.

The Pages site is a static hosted preview. It is not the full local FastAPI/SQLite/FFmpeg production backend and must not be described as a production-ready end-to-end video platform until a real provider generation and device tests pass.

## Authentication and access

- The browser app uses Supabase email/password authentication.
- Sign-up is intentionally disabled in the UI; accounts are invitation-only.
- Sign-in, password reset and explicit sign-out controls are present.
- Auth-state database loading is deferred outside the Supabase auth callback to avoid holding the auth lock while issuing database requests.
- Private workspace state is cleared on sign-out and when switching accounts.
- The user must be invited/created through Supabase Auth by a project administrator. The frontend does not expose an admin/service-role credential and must never do so.
- Supabase Auth Site URL and redirect URL settings for the Pages domain still require a manual dashboard check. The connector does not expose these Auth URL settings.

## Database and reference assets

The public schema contains:
- `projects`
- `characters`
- `shots`
- `generation_jobs`
- `feedback`
- `model_registry_snapshots`

RLS is enabled on all six application tables. Relationship policies enforce owner/project/shot/character/job consistency. The `northstar-references` Storage bucket is private and allows JPEG, PNG and WebP up to 50 MB per object. The UI applies a stricter 10 MB per image limit and allows up to five references per character. Storage policies restrict access to paths under the authenticated user's UUID.

The hosted UI syncs project metadata, characters, shot plans and generation-job metadata. Finished MP4 files are not stored permanently in Supabase.

## Agnes integration

The authenticated Edge Function supports:
- `status`: read-only check of server-side configuration flags; it does not contact Agnes, verify API-key validity, or confirm available quota.
- `create`: creates and submits one provider generation, requiring explicit user confirmation.
- `poll`: checks a submitted task and persists provider status, progress, error and result URL.
- `download`: validates job ownership and the provider media URL, then streams an MP4 to the browser without saving a permanent Northstar copy.

Reference mode signs private Storage assets for short-lived provider access. The API key remains server-side.

Required secrets and policy gates:
- `AGNES_API_KEY`
- `NORTHSTAR_AGNES_ENABLED=true`
- `AGNES_TERMS_REVIEWED=true` only after current terms are reviewed
- `AGNES_COMMERCIAL_USE_ALLOWED=true` only if the current terms permit the intended use

Never paste the API key into chat, browser code, or GitHub. Do not enable generation or submit a task until current price/quota, output rights, data retention and provider terms have been reviewed. The free promotion is not guaranteed.

## Local MP4 assembly

The hosted PWA can assemble two to five completed clips in the browser using FFmpeg.wasm. Clips are downloaded temporarily to the device, concatenated with stream copy, and the result is offered as a local download. The browser session must remain open. This is memory-intensive and may fail on low-RAM Android devices or when clips have incompatible encoding settings. It is not a substitute for the separately designed server-side long-form pipeline.

## Verification status

Verified through repository automation:
- Browser JavaScript syntax checks pass.
- Hosted HTML, referenced DOM IDs, auth callback contract, status endpoint contract and service-worker cache checks pass.
- Pages deployment workflow has run successfully for earlier app revisions; the latest deployment for the current auth/project-loading changes is still being checked at the time of this update.
- Supabase RLS is enabled on all six application tables.
- Private reference bucket and user-scoped storage policies exist.
- Supabase security advisor currently reports the leaked-password protection warning. This feature is unavailable on the current Free plan; use a unique, long password.

Not yet verified end-to-end:
- Sign-in and password reset on the user's Android device.
- Account invitation and email redirect behavior.
- Real project/character/shot CRUD using an authenticated user.
- Live Agnes API key validity, quota, terms approval and real video generation.
- Real MP4 download and local assembly on Android and Windows.

A green CI run proves source-level checks only. It does not prove the live app works on a user's device or that Agnes can generate a video.
