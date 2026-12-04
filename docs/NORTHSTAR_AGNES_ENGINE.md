# Agnes Video 2.5 Flash — optional hosted engine

## Current status

Agnes Video 2.5 Flash is recorded as a **candidate only** in the Northstar engine registry. A Rust adapter now exists for text-to-video requests, but it has not been exercised against the live service and is not enabled by default. Northstar does not submit jobs automatically.

The public API documentation currently describes:
- model ID: `agnes-video-2.5-flash`;
- 4–12 second clips at 720P;
- text, keyframe and reference modes;
- up to five reference images in Flash reference mode;
- bearer-token authentication;
- asynchronous task submission and polling;
- a shared free inference queue that can be busy, with an upstream generation cutoff of about 15 minutes.

Official API documentation: https://github.com/lcy362/agnes-video-generator/wiki/API-Docs

## Why it is an optional hosted engine

Agnes is not local inference. Prompts and any uploaded reference media are sent to the provider. It needs a free Agnes API key, and queue availability is not guaranteed. The Flash model is currently documented under a limited-time $0/second promotion; that price can change. Paid model IDs must never be selected by Northstar, and every job still requires explicit cost approval after checking the current price.

## Adapter v1 scope

The current `agnes_adapter.rs` implementation:
- accepts only the exact free model ID `agnes-video-2.5-flash`;
- accepts text-to-video only (reference-image and keyframe modes are not yet wired);
- requires a valid hosted `ExecutionPolicy`, including per-job external-processing and cost approval (the promotion is not assumed permanent);
- reads the bearer key from `AGNES_API_KEY` in the local app environment;
- submits, polls with a bounded wait, downloads to a private artifact directory, computes SHA-256, and checks the resulting MP4 with ffprobe;
- records actual output metadata in a receipt, without granting publication or training rights.

The adapter has compile/test verification pending. No live API request has been made.

## Enabling requirements

Before a Northstar Agnes adapter can be enabled:
1. The user configures the API key securely in the local application environment; never paste it into chat or commit it.
2. The exact provider terms, privacy/data handling, and commercial-use permissions are reviewed.
3. The user approves external processing for the specific shot.
4. The job is locked to the exact free model ID `agnes-video-2.5-flash`; paid model IDs are rejected.
5. A real output is downloaded into the private artifact directory, hashed, and validated with ffprobe.
6. The generation receipt records provider-managed model revision, actual dimensions, frame rate, duration, bytes and SHA-256.
7. Failed/busy submissions are retried only within a bounded job policy; no infinite polling.

## Long-form and character continuity

The raw video API creates short clips, not a complete long-form production. Northstar must orchestrate individual shots, maintain character and scene references, preserve predecessor/keyframe links where supported, evaluate continuity, and assemble only validated clips. Reference-image API payload details and upload handling must be confirmed before enabling reference mode. The current adapter is text-only and cannot yet preserve character identity through image references. Text-only generation is not sufficient evidence of character consistency.

## Cost and consent

Only the exact Flash model ID is eligible. Its current promotion is not a permanent price guarantee; Northstar must reject paid model identifiers and require fresh user cost approval for every job. Even though Flash is documented as free, the job must still pass Northstar's hosted-processing and cost-approval gates. A hosted request is never launched merely because an engine appears in the catalogue.
