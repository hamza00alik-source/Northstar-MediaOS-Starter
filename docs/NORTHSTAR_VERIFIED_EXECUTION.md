# Verified shot execution preparation

The shot worker separates planning from inference. `prepare_execution` loads a queued job, re-runs the engine registry against the current device profile, and checks that the selected engine and job approvals agree. It does not invoke an adapter.

## Required path before adapter execution

Call `prepare_execution_with_verified_assets` with:
- the durable `ShotStore`;
- the queued job ID;
- the current `EngineRegistry`;
- a fresh `DeviceProfile`;
- bytes loaded from the trusted local asset store, keyed by asset ID.

The function prepares the route, then verifies every asset in the immutable shot packet against its SHA-256 digest. Missing bytes or a mismatch fail closed with `WorkerError::AssetDigestMismatch`. Only the returned `ExecutionPlan` should be handed to an adapter boundary.

The byte map must come from the local asset store, not a provider response or an untrusted download. The adapter must still revalidate runtime capabilities, execution policy, output directory confinement, and the actual output file digest after inference.

## Important boundary

This is a safety gate, not a video generator. It does not download weights, call Agnes/Wan/ComfyUI, run a model, or create an output video. Candidate engines remain disabled until their runtime, licensing, hardware requirements, and cost/processing conditions have been reviewed and explicitly enabled.
