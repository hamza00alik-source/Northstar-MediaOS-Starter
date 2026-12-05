# Northstar hosted preview — backend setup

This document describes the Supabase backend currently provisioned for Northstar. A separate static hosted PWA frontend now exists under `cloudflare-pages/` and is wired in source to Supabase Auth, project metadata and the Agnes Edge Function. It has not yet been deployed to Cloudflare or browser-tested, and no public app URL is claimed.

## Provisioned project

- Supabase project: Northstar-MediaOS
- Project reference: myqznpyissltfkbhinzr
- Region: ap-south-1
- Status at setup: ACTIVE_HEALTHY
- Edge Function: northstar-agnes-video (JWT verification enabled)
- Function endpoint: https://myqznpyissltfkbhinzr.supabase.co/functions/v1/northstar-agnes-video

## Database

The initial migration creates:
- projects
- characters
- shots
- generation_jobs
- feedback
- model_registry_snapshots

RLS is enabled on every application table. Policies restrict each row to its owner and additionally verify project/shot/character/job relationships. A private Storage bucket named northstar-references accepts only JPEG, PNG, and WebP images up to 50 MB, with object paths beginning with the authenticated user's UUID. Character records can hold up to five reference image paths in the reference_asset_paths column; the hosted UI uploads up to five images per character, each limited to 10 MB. The free plan's total storage quota is much smaller than a production media archive; do not store finished MP4s here.

## Agnes Edge Function

The deployed function supports POST actions:
- create: creates a durable generation job, submits a 4–12 second 720P text-to-video or reference-to-video task to Agnes Flash, and saves the provider task ID.
- poll: polls a job owned by the authenticated user and updates its status/result metadata.

Reference-to-video requests now accept only private Storage object paths under the caller's own user/project folder. The function creates short-lived signed URLs (15 minutes) for Agnes and stores only the private object paths in the job request metadata. Arbitrary external image URLs are not accepted by this hosted function.

Request example:
```json
{
  "action": "create",
  "confirm_external_generation": true,
  "project_id": "YOUR-OWNED-PROJECT-UUID",
  "prompt": "A cinematic scene...",
  "seconds": 8,
  "mode": "text",
  "aspect_ratio": "16:9"
}
```

Poll example:
```json
{
  "action": "poll",
  "confirm_external_generation": true,
  "job_id": "YOUR-OWNED-JOB-UUID"
}
```

Both calls require a valid Supabase Auth access token in the Authorization Bearer header. Edge Function JWT verification is enabled. Keyframe mode is intentionally disabled in this hosted preview. The function never returns the Agnes API key.

## Required secret setup (not completed)

The Supabase connector used for this setup does not expose a secret-setting action. Set these values in Supabase Dashboard → Edge Functions → Secrets before enabling generation:

- AGNES_API_KEY — private Agnes API key
- NORTHSTAR_AGNES_ENABLED — set to true only after the current Agnes account quota and terms are checked
- AGNES_TERMS_REVIEWED — true only after reviewing current Agnes terms
- AGNES_COMMERCIAL_USE_ALLOWED — true only if the current terms explicitly permit the intended use
- AGNES_BASE_URL — optional; defaults to https://apihub.agnes-ai.com/v1

Do not put these values in GitHub, browser code, project exports, or chat. The function deliberately returns a configuration error until all required switches and the API key are set. No Agnes video has been generated or billed by this setup.

## Current limits and release blockers

- No Cloudflare Pages site or public Studio URL has been created.
- The hosted PWA source is connected to Supabase Auth, project metadata and this function, but the Pages site has not yet been deployed or browser-tested.
- The hosted PWA includes email/password signup and sign-in UI, but the Supabase Auth email-confirmation and redirect settings have not yet been configured or tested.
- No real Agnes job has been submitted or polled; the function returns a configuration error until the private key and explicit terms switches are added.
- Hosted Studio now supports character records, up to five private reference images per character, and an ordered shot planner. A planned shot can be selected and submitted as one Agnes clip with an optional linked character reference.
- This function stores job metadata only; it does not download MP4s or run FFmpeg.
- Supabase Free Storage is for small reference assets, not long-form video archives.
- The current Render Docker deployment remains blocked by payment information and has not been created.
- Do not describe cross-device sync as complete until Android and Windows have passed a real export/restore or authenticated sync test.

## Security review

- Supabase security advisor returned no security lint findings at initial setup.
- Performance advisor initially flagged missing indexes on foreign keys; indexes were added in a follow-up migration.
- Re-run security and performance advisors after further schema changes.
- Keep RLS enabled. Never expose service-role or secret keys in the PWA.
