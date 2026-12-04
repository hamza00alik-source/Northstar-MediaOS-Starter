# Agnes Video 2.5 Flash — optional hosted engine

## Current status

Agnes Video 2.5 Flash remains a **candidate only** in the Northstar engine registry. The Rust adapter now has text-to-video and reference-image-to-video entry points, but it has not been exercised against the live service and is not enabled by default. Northstar does not submit jobs automatically.

The public API documentation describes:
- model ID: `agnes-video-2.5-flash`;
- 4–12 second clips at 720P;
- text, keyframe and reference modes;
- up to five reference images in Flash reference mode;
- bearer-token authentication;
- asynchronous task submission and polling;
- a shared free inference queue that can be busy, with an upstream generation cutoff of about 15 minutes.

Official API documentation: https://github.com/lcy362/agnes-video-generator/wiki/API-Docs

## Why it is an optional hosted engine

Agnes is hosted inference, not local/offline inference. Prompts and any supplied reference images are sent to the provider. Northstar's current reference entry point accepts **public HTTPS image URLs only**; it does not upload private local PWA assets. It requires an Agnes API key, and queue availability is not guaranteed. The Flash model has been documented under a limited-time $0/second promotion; that price can change. Paid model IDs must never be selected, and every job still requires explicit cost approval.

## Adapter v1 scope

The current `agnes_adapter.rs` implementation:
- accepts only the exact model ID `agnes-video-2.5-flash`;
- exposes text-to-video and reference-image-to-video (1–5 public HTTPS image URLs); keyframe mode is not wired;
- requires a valid hosted `ExecutionPolicy`, including per-job external-processing and cost approval;
- reads the bearer key from `AGNES_API_KEY` in the local app environment;
- submits and polls with a bounded wait;
- downloads into a private artifact directory with a 1 GiB limit and SHA-256 calculation;
- checks the resulting MP4 with ffprobe and validates dimensions/aspect ratio, frame rate and duration against the request;
- records actual output metadata in a receipt, without granting publication or training rights.

Automated Rust tests cover adapter validation and fail-closed execution behavior. Check the repository's latest CI run before treating a given revision as verified. These are code-level tests, not a live provider integration test. No live API request has been made.

## Enabling requirements

Before a Northstar Agnes adapter can be enabled:
1. The user configures the API key securely in the local application environment; never paste it into chat or commit it.
2. The exact provider terms, privacy/data handling, and commercial-use permissions are reviewed.
3. The user approves external processing for the specific shot.
4. The job is locked to the exact model ID `agnes-video-2.5-flash`; paid model IDs are rejected.
5. Reference images are supplied only through public HTTPS URLs whose sharing and processing are authorized. Private local asset upload is not implemented.
6. A real output is downloaded into the private artifact directory, hashed, and validated with ffprobe.
7. The generation receipt records provider-managed model revision, actual dimensions, frame rate, duration, bytes and SHA-256.
8. Failed/busy submissions are handled within a bounded job policy; no infinite polling.

## Long-form and character continuity

The raw video API creates short clips, not a complete long-form production. Northstar must orchestrate individual shots, maintain character and scene references, preserve predecessor/keyframe links where supported, evaluate continuity, and assemble only validated clips. Reference mode currently sends an `images` array with `<Picture N>` prompt markers. The adapter's prompt tells the provider to use references for identity, appearance, costume and style, but this is not a guarantee of consistent identity across shots. Character continuity still needs output evaluation and a multi-shot production workflow. Text-only generation is not sufficient evidence of character consistency.

## Cost, consent and limitations

Only the exact Flash model ID is eligible. Its current promotion is not a permanent price guarantee; Northstar requires explicit cost approval for every hosted job. A hosted request is never launched merely because an engine appears in the catalogue. The Rust shot worker now exposes an explicit `execute_agnes_reference_shot` boundary. It rebuilds the execution plan from the persisted queued job and the current `EngineRegistry`/`DeviceProfile`, compares that result with the supplied plan, and re-verifies local asset bytes against SHA-256 before any provider call. It resolves each asset to an explicitly supplied public HTTPS URL, constructs the reference-conditioned continuity prompt, starts the durable job, invokes the adapter, and persists success/failure with the output receipt. It refuses to execute unless the live registry independently selects a profile marked Installed and ReviewedForUse; the default Agnes catalogue remains CandidateOnly / ReviewRequired, so it cannot currently run. This is a backend integration point, not yet connected to the PWA or a user-facing approval screen. It has not generated a real video in this project.
