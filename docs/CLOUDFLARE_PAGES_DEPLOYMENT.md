# Deploy the Northstar hosted PWA on Cloudflare Pages

This is a static PWA deployment guide. It does not deploy the Python/FFmpeg backend, does not make a public video archive, and does not enable Agnes until its private secret and current terms have been configured.

## Create the Pages project

1. Sign in to Cloudflare Dashboard.
2. Open **Workers & Pages** → **Create** → **Pages** → **Connect to Git**.
3. Select repository `hamza00alik-source/Northstar-MediaOS-Starter`.
4. Select branch `feature/northstar-web-app`.
5. Use these build settings:
   - Framework preset: **None**
   - Root directory: **/**
   - Build command: leave empty
   - Build output directory: **cloudflare-pages**
6. Save and deploy.

A Cloudflare Pages project named `northstar-mediaos` has been created. Its reserved subdomain is `northstar-mediaos.pages.dev`, but no deployment exists yet, so that URL is not live. Connecting GitHub through the Cloudflare API returned an internal Git installation error (401). A later attempt to attach GitHub to the existing Direct Upload project was rejected by Cloudflare (source cannot be changed on a Direct Upload project). The project therefore needs to be recreated as a Git-integrated Pages project after the GitHub App is authorized, or deployed through the Direct Upload asset workflow.

## Enable automatic Direct Upload

In GitHub repository Settings → Secrets and variables → Actions → New repository secret, add:

- `CLOUDFLARE_API_TOKEN`: an account API token with Cloudflare Pages **Edit** permission
- `CLOUDFLARE_ACCOUNT_ID`: the account ID for the Cloudflare account containing the Pages project

The workflow does not print either secret. Once both are configured, push a change under `cloudflare-pages/` or manually run **Deploy Northstar Pages** from GitHub Actions. It uses Wrangler to deploy the existing Direct Upload project. If the secrets are absent, the workflow skips deployment rather than failing or exposing credentials.

Do not use a Global API Key. Do not commit the token to the repository.

## What the hosted PWA does

- Email/password sign-up and sign-in through Supabase Auth.
- Create, edit, list and sync project metadata across signed-in devices.
- Persist project metadata and generation-job records across signed-in devices.
- Create character profiles and upload up to five private reference images per character.
- Plan ordered shots and associate each shot with a character.
- Submit one selected shot or explicitly submit all planned shots as separate Agnes Flash jobs.
- Poll job status through the authenticated Supabase Edge Function.
- Offer an installable PWA shell.

The app uses the Supabase publishable key in browser code. This key is designed to be public; Row Level Security protects user data. Never replace it with a secret or service-role key.

## Supabase setup

Project: `Northstar-MediaOS`  
Project ref: `myqznpyissltfkbhinzr`

The database schema, ownership policies, private reference-image bucket and authenticated Edge Function have already been provisioned. The function is:

`https://myqznpyissltfkbhinzr.supabase.co/functions/v1/northstar-agnes-video`

Before sign-up works, check Supabase Dashboard → Authentication → URL Configuration and add the eventual Cloudflare Pages hostname to the allowed redirect/site URL list. Configure email confirmation and SMTP according to the account's desired security and delivery setup. The browser app does not bypass email confirmation.

## Agnes secrets — not configured yet

The function deliberately refuses generation until all required values exist in Supabase Dashboard → Edge Functions → Secrets:

- `AGNES_API_KEY`
- `NORTHSTAR_AGNES_ENABLED=true`
- `AGNES_TERMS_REVIEWED=true`
- `AGNES_COMMERCIAL_USE_ALLOWED=true`
- Optional `AGNES_BASE_URL=https://apihub.agnes-ai.com/v1`

Only set the final three switches after reviewing the current Agnes account quota, terms and intended commercial-use rights. Do not place the API key in GitHub or browser settings. The connected Supabase tool in this session does not provide a secret-setting action, so this final step must be completed in the Supabase Dashboard by the account owner.

## Current limitations

- The original local Python/SQLite/FFmpeg dashboard remains separate and unchanged.
- This hosted preview stores project metadata and job state, not finished MP4 files.
- Video result URLs are shown as links; browser download/CORS behavior has not been verified with a live Agnes task.
- The hosted multi-shot action submits one provider task per planned shot, sequentially, after a cost/quota warning and explicit confirmation. It does not assemble those clips into a final long-form MP4.
- Character reference images are stored in the private Supabase bucket. The Edge Function creates short-lived signed URLs for Agnes; arbitrary external image URLs are not accepted by this function.
- Keyframe mode is disabled in the hosted Edge Function.
- The app has not yet been browser-tested on the user's Android device or on Windows.
- The Cloudflare Pages project exists, but no deployment has completed and the reserved subdomain is not yet live.

## Automated source checks

GitHub Actions workflow `Northstar hosted PWA checks` completed successfully for the hosted PWA branch and PR. It passed Node syntax checks for the browser JavaScript and verified the expected static assets and UI controls. This does not replace live-browser or device acceptance testing.

## First verification checklist

After adding the two GitHub deployment secrets and configuring Supabase Auth:
1. Open the Pages URL and create an account.
2. Confirm email if enabled, then sign in.
3. Create a project, edit it, save, refresh, and sign in on a second device to verify metadata sync.
4. Verify another account cannot see the first account's project.
5. Do not enable Agnes until the account owner has reviewed current terms and added secrets.
6. After secrets are configured, run one low-cost test clip only after checking the current provider price/quota; then poll and inspect the returned video URL.
7. Keep all finished MP4s downloaded locally and backed up separately.
