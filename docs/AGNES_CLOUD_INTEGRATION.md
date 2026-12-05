# Agnes Video 2.5 Flash integration

Northstar now contains an optional hosted-provider adapter for Agnes Video 2.5 Flash.
It is separate from the existing optional local Agnes Video Generator integration.

## What it does

- Creates asynchronous 4–12 second, 720P video jobs with `agnes-video-2.5-flash`.
- Supports text-to-video, image-reference generation (up to five HTTPS reference image URLs), and first/last keyframe mode.
- Polls the official result endpoint with both `video_id` and `model_name`.
- Returns the provider's result URL when completed. Northstar's long-form worker can download completed MP4s from the Agnes output CDN, verify the MP4 signature, then assemble the approved scene sequence locally. It never publishes or trains on the output.
- Keeps the API key in the local process environment. It is never accepted in request JSON or stored in Git.

Agnes Flash does not support reference videos. Longer productions are assembled by Northstar from separately generated and reviewed shots; a 20–30 second result is not one uninterrupted model generation.

## Configure locally

Create an Agnes Platform account and request an API key at https://platform.agnes-ai.com/.

Set these variables in the environment of the machine running Northstar (do not commit them):

```sh
AGNES_API_KEY=your_private_key
AGNES_BASE_URL=https://apihub.agnes-ai.com/v1
MEDIAOS_AGNES_CLOUD_ENABLED=true
MEDIAOS_AGNES_TERMS_REVIEWED=true
MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED=true
```

The two review switches are deliberate gates. Read the current Agnes terms and confirm that your intended use is permitted before setting them. Flash has been described as a limited-time free/promotion model in public Agnes materials; quotas, eligibility, price and availability can change. Confirm the current status in your Agnes Platform account before generating. No free-tier guarantee is hard-coded.

Never paste the API key into the Studio, browser JavaScript, a GitHub issue, a source file, or a chat message. Configure it only in the local backend environment.


### Windows PowerShell

When Northstar's backend is running on your Windows computer, open PowerShell in the project folder and set the key for that terminal session only:

```powershell
$env:AGNES_API_KEY = Read-Host "Paste Agnes API key"
$env:AGNES_BASE_URL = "https://apihub.agnes-ai.com/v1"
$env:MEDIAOS_AGNES_CLOUD_ENABLED = "true"
$env:MEDIAOS_AGNES_TERMS_REVIEWED = "true"
$env:MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED = "true"
python -m uvicorn mediaos.api:app --host 127.0.0.1 --port 8000
```

Do not share the terminal or its history while entering credentials. Close the terminal when finished to discard these session variables. This backend setup is not yet an Android one-tap installation; Android-only operation needs a separately tested local runtime or a backend you control.

## Northstar long-form scene workflow

After creating and approving a Northstar story run, use the dedicated scene workflow:

```http
POST /orchestration/runs/{run_id}/submit-agnes-flash-video
Content-Type: application/json
```

```json
{
  "confirm_external_generation": true,
  "reference_images": ["https://your-approved-host.example/character-reference.png"],
  "aspect_ratio": "16:9"
}
```

The reference images are optional. If supplied, the same up-to-five reference images are sent with each storyboard shot to support recurring-character consistency. The backend saves each returned video ID immediately so partially submitted runs can be resumed without resubmitting completed jobs. The existing `POST /orchestration/runs/{run_id}/poll-video` route polls each job, retrieves completed MP4s, and runs the existing local FFmpeg timeline assembly and technical inspection. Use `POST /orchestration/runs/{run_id}/start-video-worker` to request bounded background polling. This workflow is separate from the older loopback Agnes service.

Flash shots remain separate generations of 4–12 seconds each. Northstar joins them into the requested timeline; assembly does not guarantee seamless character identity or motion. Inspect and approve the resulting video manually.

The downloader accepts only HTTPS MP4 URLs on the Agnes output CDN, caps each download at 500 MB, and verifies the MP4 file signature. The exact CDN hostname may change; if Agnes changes it, update the allowlist only after verifying the official output domain.

## Local API

Submit one shot:

```http
POST /providers/agnes/video
Content-Type: application/json
```

```json
{
  "prompt": "A cinematic close-up of a character walking through a sunlit market, steady camera movement",
  "seconds": 8,
  "mode": "reference",
  "aspect_ratio": "16:9",
  "reference_images": ["https://your-approved-host.example/character-reference.png"],
  "confirm_external_generation": true
}
```

For text-only shots, use `"mode": "text"` and omit reference fields. For keyframes, use `"mode": "keyframe"` and provide `first_frame_url`, `last_frame_url`, or both. The explicit confirmation field means the request may send the prompt and reference URLs to Agnes for hosted inference.

The response includes `video_id`. Poll it:

```http
GET /providers/agnes/video/{video_id}?confirm_external_generation=true
```

A completed response from this one-shot endpoint includes the result URL; it does not automatically fetch, publish or approve the output. The long-form scene workflow above performs controlled retrieval and local assembly after the user submits the approved storyboard.

## Security and limitations

- Only the documented international HTTPS base URLs are accepted.
- API keys are sent in the Authorization header and are never returned by the API.
- Only public HTTPS image URLs are accepted as references in this first integration. Local device images need a deliberate upload/hosting workflow and are not uploaded automatically.
- The adapter does not retry or poll in a background loop; callers control polling and can back off on rate limits.
- The integration tests use mocked HTTP responses. They prove request construction and validation, not live account access or successful neural generation.
- Check current Agnes API docs and account quota before production use: https://agnes-ai.com/en/docs/overview
