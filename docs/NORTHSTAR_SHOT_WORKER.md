# Northstar Shot Worker Boundary

## Purpose

The shot worker is the guarded boundary between durable approved shot jobs and a future inference adapter. It does not generate video, contact providers, download models, or execute arbitrary commands.

## Execution preparation

`shot_worker::prepare_execution`:

1. Loads the immutable shot packet and job from `ShotStore`.
2. Requires the job to be in `Queued` state and to name a selected engine.
3. Rebuilds a bounded image-to-video route request from the packet.
4. Calls `EngineRegistry::route` using the current device profile and this job's explicit hosted/cost approvals.
5. Requires the registry-selected engine to match the engine already recorded on the queued job.
6. Rechecks generation, license, hosted-processing, cost, and runtime/hosted flags.
7. Returns an `ExecutionPlan` containing the packet, exact engine profile, and route decision.

The adapter is not invoked. A future executor must recheck approvals immediately before side effects and enforce the exact adapter capability profile.

## Asset verification

`verify_packet_assets` requires local bytes for every packet asset and verifies each SHA-256 digest. The caller must obtain these bytes from the trusted local asset store. A packet digest string alone is not proof that the bytes are intact.

## Durable lifecycle enforcement

`ShotStore::save_job` now reloads the prior job and checks:
- packet/job shot IDs remain aligned;
- expected prior state matches;
- the state transition belongs to the allowed lifecycle graph;
- the SQL update still uses compare-and-swap to reject stale concurrent writes.

The packet snapshot remains immutable. This is a state-transition guard, not a full authorization system; approval records must still be created by the trusted application boundary.

## Important limitations

- No concrete local or hosted video adapter is enabled.
- No mock adapter is presented as actual generation.
- No model is downloaded or trained.
- Output receipt bytes still need independent file hashing and media inspection before a job can be marked successful.
- Aspect-ratio mapping uses a bounded 1280x720 routing canvas; the selected adapter must apply its own exact supported dimensions.
- The engine registry still requires a verified installed profile and reviewed license. Candidate entries such as Agnes and Wan remain non-routable until those checks are completed.
