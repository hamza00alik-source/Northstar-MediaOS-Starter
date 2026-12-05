# Northstar browser web app

Northstar's production dashboard is now an installable Progressive Web App (PWA). It uses the same FastAPI production API and can be opened in a normal mobile or desktop browser.

## Browser use

When the backend is running, open `/dashboard`.

- Android: open the HTTPS dashboard in Chrome, use the browser menu, then choose **Install app** or **Add to Home screen**.
- Windows: open the HTTPS dashboard in Chrome or Edge and use the install icon in the address bar or the browser menu.
- The app shell (dashboard HTML and manifest) can be cached for offline opening. Production data, job state, model results, credentials and MP4 files are never cached by the service worker; those features require a live backend connection.

## Hosted deployment architecture

The intended hosted shape is one HTTPS origin serving the PWA and the FastAPI backend, with:

- a persistent mounted data volume for SQLite and generated MP4s (`/data` in the supplied Dockerfile);
- server-side environment variables for Agnes credentials and provider policy gates;
- a protected, single-user or authenticated API before any public exposure;
- HTTPS for browser installation and secure credential handling.

The supplied `Dockerfile` is a portable container starting point. It installs FFmpeg, serves the FastAPI app, and places the database and videos under `/data`. The host must actually mount persistent storage there. A container filesystem without a persistent volume can lose database records and generated videos when it restarts or redeploys.

## Important deployment blocker

**Do not expose the current API publicly yet.** The FastAPI service now has a single-operator HTTP Basic Auth guard when public mode is enabled. It is not a multi-user identity system; the database assumes a single trusted operator. The dashboard includes sensitive production actions and rights gates. Before a public internet deployment, configure the auth guard, TLS termination, platform rate limits, private secrets and persistent database/video storage. Per-user authorization and multi-user support are not implemented. A random public URL is not a security boundary.

Vercel static hosting alone is not enough for the complete production system: the current workflow uses SQLite, local FFmpeg, downloaded MP4 files and background polling. A serverless filesystem is not durable storage, and a static frontend cannot execute these backend workflows. A compatible container host with persistent storage is required for the current architecture.

## Private access protection

The hosted API includes an HTTP Basic Auth guard for a single operator. Set these variables only in the backend host's private environment:

- `MEDIAOS_PUBLIC_DEPLOYMENT=true`
- `MEDIAOS_AUTH_USERNAME` = your chosen login name
- `MEDIAOS_AUTH_PASSWORD` = a long, unique password (at least 20 random characters recommended)

In public mode, all routes except the minimal `/health` endpoint require credentials. Requests require HTTPS (or a correctly configured trusted reverse proxy that sets `X-Forwarded-Proto: https`). Requests with a cross-origin `Origin` are rejected. If credentials are missing, application routes fail closed with HTTP 503.

The browser will show its native sign-in prompt when first opening Northstar. This is a simple single-user gate, not a multi-user identity system. The hosting provider must terminate TLS and must not allow untrusted clients to spoof proxy headers. Use a unique password and rotate it if exposed. Add platform-level rate limiting and backups before production use.

## Persistent storage

Mount a persistent disk at `/data`. The Docker image uses `/data/mediaos.db` for SQLite and `/data/videos` for completed video files. Back up the SQLite database and video directory together. Do not use an ephemeral container filesystem for production records or generated MP4s.

## Agnes credentials

Set `AGNES_API_KEY`, `AGNES_BASE_URL`, `MEDIAOS_AGNES_CLOUD_ENABLED`, `MEDIAOS_AGNES_TERMS_REVIEWED`, and `MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED` only in the backend host's private environment settings. Never place the API key in frontend code, browser storage, a public repository, or a chat. Verify the current Agnes price/quota and terms in the provider account before each production period; a promotional free rate is not guaranteed.

## Verification boundary

The PWA manifest and service-worker endpoints are part of the app source. CI can verify that they are served, but cannot prove successful installation on the user's Android phone or Windows device. No public production URL is claimed by this change. The first genuine Agnes-generated MP4 still requires a configured private key, an eligible quota, explicit approval, and human review.

## Render deployment preview

A Render Blueprint is included in `render.yaml` for a Singapore-region Docker web service with a 1 GB persistent disk mounted at `/data`. The Blueprint planning request was blocked by Render with `need_payment_info`; no web service, disk, or deployment was created. The plan uses a paid Starter service because the complete FFmpeg + persistent-video workflow cannot be hosted on a static-only free site. Do not approve or create paid resources until the user has reviewed the price and explicitly authorized the cost. The Agnes API key and operator credentials are manual private environment values and are not committed to the repository.


## Hosted preview: direct MP4 delivery

The Cloudflare Pages preview uses Supabase Auth and the `northstar-agnes-video` Edge Function. When a provider job is completed, the signed-in owner can request **Download MP4**. The Edge Function checks job ownership and completion, validates the provider URL against the HTTPS Agnes media-host allowlist, rejects redirects, checks the MP4 signature and streams the response to the browser as an attachment. The browser saves the MP4 locally; the hosted preview does not upload it to Supabase Storage or retain a permanent cloud video copy.

This delivery path is a transient proxy, not a video archive. A download must be retried if the provider's temporary result URL expires or becomes unavailable. Large downloads are limited to 500 MB. The browser must remain open until the download completes. Project records and private character references remain in Supabase.

The static hosted preview still does not perform server-side FFmpeg assembly of a multi-shot film. It can submit individual shot jobs and download each completed clip. Long-form stitching, final continuity review and a single assembled MP4 download require the separate FastAPI/FFmpeg backend or a future browser-side assembly implementation.
