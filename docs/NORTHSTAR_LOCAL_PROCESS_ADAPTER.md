# Northstar Local Process Inference Adapter

Status: opt-in execution boundary implemented; no model backend is bundled or enabled by default.

## What it does

`LocalProcessWorker` launches an application-configured executable as a child process and sends one JSON-line `WorkerMessage::Generate` request to stdin. It expects one JSON `WorkerResponse::Completed` on stdout. It does not invoke a shell, download models, contact a provider, or infer an executable from a job payload.

The configured executable is trusted application configuration. It must be an absolute path to a regular file. Its working directory and artifact root are canonicalized. The child receives a cleared environment. Fixed arguments are configured by the application, not supplied by a prompt or task payload.

## Response contract

The worker must return a protocol-version-1 `completed` response with a `GenerationReceipt` and a safe relative output path. The receipt must match the requested request ID, model ID, pinned model revision, local runtime, dimensions and frame rate. The duration must be within one second of the requested duration.

Relative output paths are resolved under the configured artifact root. Absolute paths are accepted only if canonical resolution still places the file inside that root. The core then independently verifies that the result is a regular file and that its byte count and SHA-256 match the receipt.

Stdout is limited to 64 KiB retained data and stderr to 16 KiB retained data; both pipes are drained to avoid pipe-buffer deadlocks. The process has a configured timeout and is killed on timeout. Non-zero exits, malformed responses, oversized responses, mismatched receipts and invalid artifacts fail closed.

## Important limitations

- This is an execution adapter, not a model. It does not include weights, inference kernels, model installation, or model-specific request translation.
- The lower-level `execute` method verifies file identity and bytes only. Use `execute_video` for video jobs: it additionally invokes the separately configured `ffprobe` executable, checks for an MP4-family container and a real video stream, and compares dimensions, frame rate and duration with the generation receipt.
- The timeout kills the direct child process. Production deployment should additionally use OS-level process-group/job-object termination and resource limits to contain worker descendants.
- Hash verification has a time-of-check/time-of-use risk if an untrusted process can modify the artifact directory concurrently. Keep that directory private to the worker service until verification completes.
- No adapter is automatically instantiated. The application must explicitly configure a reviewed model, executable, capabilities and local execution policy.

## Worker implementation guidance

A model-specific worker should:
1. Read exactly one JSON line from stdin.
2. Reject unknown protocol versions and requests outside its declared capability profile.
3. Confirm that the requested model revision is the installed, pinned revision.
4. Re-check local execution policy before inference.
5. Write output only inside the supplied, preconfigured artifact directory (the directory should be passed through trusted worker configuration, not arbitrary request fields).
6. Produce a receipt using the actual output bytes and model metadata.
7. Write exactly one JSON response to stdout; diagnostics belong on stderr.

Do not mark procedural motion-graphics output as neural video generation. A real model backend must be independently identified in its receipt and tested with an actual inference sample.
