# Northstar MediaOS — zero-cost hosting architecture

Status: architecture decision record; not a deployment or a claim that a live service exists.

## Decision

Do not deploy the current Docker/SQLite/FFmpeg backend to a paid always-on host. Keep the current Python backend as the full local/self-hosted runtime, and prepare a separate browser-first hosted mode built around:

1. **Cloudflare Pages** for the static installable PWA. Static asset requests are free and unlimited on the Pages free plan. Keep dynamic requests out of Pages Functions unless needed.
2. **Supabase Free** for sign-in, project metadata, job metadata, and small reference assets. Keep Row Level Security enabled for every user-owned table and bucket. The Agnes credential must never be sent to the browser.
3. **Supabase Edge Functions** for short authenticated orchestration calls that need the Agnes secret. Store it as a project secret. Functions are suitable for short request/response orchestration, not long-running FFmpeg or model inference.
4. **Browser/device storage** as the primary place for full-resolution source assets and finished MP4s. Continue encrypted portable project backup/export so Android and Windows can exchange project state manually. Do not imply automatic cross-device sync.
5. **Local FFmpeg / browser-side assembly** as a separate capability. Do not claim that Cloudflare Workers or Supabase Edge Functions can run the current native FFmpeg pipeline.

## Why this is the safest free-tier fit

- Cloudflare Pages static assets are free and unlimited; Pages Functions use Workers quotas. Workers Free currently includes 100,000 requests/day and a 10 ms CPU limit per invocation. Heavy video processing is not a fit.
- Supabase Free currently includes 500 MB database size, 1 GB file storage, and 5 GB egress plus 5 GB cached egress. Free projects can pause after a week of low activity.
- Supabase Free's global file upload limit cannot exceed 50 MB. This makes it unsuitable as the primary archive for long-form MP4s. Use it only for small assets and metadata until another no-cost durable video-storage option is verified.
- Supabase Edge Functions support secret environment variables, so AGNES_API_KEY can remain server-side. Never commit it to GitHub or place it in frontend configuration.

## Capability boundaries

| Capability | Hosted free mode | Local/self-hosted mode |
|---|---|---|
| Installable Studio UI | Yes | Yes |
| Story, character, shot planning | Yes | Yes |
| Project/job metadata | Supabase Free quota | SQLite/local DB |
| Small reference images | Supabase Storage quota | Device filesystem/browser storage |
| Agnes task submission/polling | Edge Function, subject to provider quotas | Python backend |
| Full-size MP4 archive | Device download/export; cloud archive not promised | Device filesystem |
| FFmpeg assembly | Not on Edge Functions; browser/device path must be tested | Native FFmpeg |
| Local neural video models | Not hosted | Only on hardware that passes preflight |
| Cross-device memory | Supabase metadata sync when configured | Encrypted manual export/import fallback |

## Security requirements before enabling hosted mode

- Require Supabase Auth and validate the caller's user identity inside every Edge Function.
- Apply Row Level Security so a user can access only their own projects, jobs, and storage objects.
- Keep AGNES_API_KEY in Supabase Function secrets only.
- Do not accept arbitrary callback URLs or arbitrary remote file URLs from the browser.
- Add per-user generation limits, idempotency keys, request-size limits, and clear provider quota/error handling.
- Do not expose service-role or secret keys in the PWA.
- Do not store provider credentials in localStorage, IndexedDB, project exports, logs, or GitHub.
- Preserve explicit user confirmation before external video generation.
- Keep video downloads as user-initiated actions and verify file type/size before saving.

## Implementation sequence

1. Keep the existing PR #2 PWA and current Python backend unchanged until a replacement path is tested.
2. Add a hosted-mode adapter with an explicit backendMode setting (local or hosted); no silent fallback that loses project data.
3. Define Supabase schema for projects, characters, shots, generation jobs, feedback, and model registry snapshots. Use owner IDs and RLS policies.
4. Add Edge Functions for create-generation-job and poll-generation-job. They call the existing Agnes API contract and return normalized task state; they do not run FFmpeg.
5. Add quota-aware reference-image storage with strict file-size checks.
6. Implement browser-side result download and test against real Agnes responses. If provider CORS or URL expiry prevents safe browser downloads, stop and select a verified relay/storage design rather than assuming it works.
7. Add a browser-side assembly proof-of-concept and benchmark it on Android before enabling long-form assembly in hosted mode.
8. Test restore/export across two independent devices. Only then describe hosted sync as working.
9. Keep the Python/FFmpeg runtime available for Windows and capable local machines; local neural inference remains opt-in after hardware checks.

## Release gates

Hosted mode must remain labelled **Preview** until all of the following are demonstrated:
- Authenticated user isolation and RLS tests pass.
- Agnes task submission, polling, and MP4 download succeed with a real provider task.
- API key is absent from browser network responses, source maps, logs, and exports.
- A project can be exported from Android and restored on Windows (and vice versa).
- Large MP4 behavior is explicit and tested; no claim of unlimited or permanent cloud video storage.
- Browser assembly completes on the target Android device without freezing or exhausting memory.

## Official plan/technical references checked 2026-12-05

- Cloudflare Workers pricing and free limits: https://developers.cloudflare.com/workers/platform/pricing/
- Cloudflare Pages Functions pricing: https://developers.cloudflare.com/pages/functions/pricing/
- Supabase plan quotas: https://supabase.com/pricing
- Supabase free-project pausing: https://supabase.com/docs/guides/platform/free-project-pausing
- Supabase Storage file limits: https://supabase.com/docs/guides/storage/uploads/file-limits
- Supabase Edge Function secrets: https://supabase.com/docs/guides/functions/secrets
- Supabase Edge Functions use cases and limitations: https://supabase.com/docs/guides/functions
