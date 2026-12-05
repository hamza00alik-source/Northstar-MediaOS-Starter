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

**Do not expose the current API publicly yet.** The current FastAPI service has no user authentication or authorization and its database assumes a single trusted operator. The dashboard includes sensitive production actions and rights gates. Before a public internet deployment, Northstar needs authentication, per-user authorization, rate limits, CSRF/origin protections as appropriate, secret management, and a persistent database/storage design. A random public URL is not a security boundary.

Vercel static hosting alone is not enough for the complete production system: the current workflow uses SQLite, local FFmpeg, downloaded MP4 files and background polling. A serverless filesystem is not durable storage, and a static frontend cannot execute these backend workflows. A compatible container host with persistent storage is required for the current architecture.

## Agnes credentials

Set `AGNES_API_KEY`, `AGNES_BASE_URL`, `MEDIAOS_AGNES_CLOUD_ENABLED`, `MEDIAOS_AGNES_TERMS_REVIEWED`, and `MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED` only in the backend host's private environment settings. Never place the API key in frontend code, browser storage, a public repository, or a chat. Verify the current Agnes price/quota and terms in the provider account before each production period; a promotional free rate is not guaranteed.

## Verification boundary

The PWA manifest and service-worker endpoints are part of the app source. CI can verify that they are served, but cannot prove successful installation on the user's Android phone or Windows device. No public production URL is claimed by this change. The first genuine Agnes-generated MP4 still requires a configured private key, an eligible quota, explicit approval, and human review.
