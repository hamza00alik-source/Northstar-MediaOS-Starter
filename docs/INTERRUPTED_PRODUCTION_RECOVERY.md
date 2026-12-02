# Interrupted production recovery

Northstar v1.8 adds deterministic recovery for local FFmpeg renders. A render uses the stable output name `northstar-{run_id}.mp4` inside `MEDIAOS_OUTPUT_DIR`.

## Crash windows covered

1. **FFmpeg wrote the MP4, but the process stopped before asset registration.** On the next execution of the same durable render task, MediaOS probes the existing file, hashes it, registers one pending video asset and finalizes the run. FFmpeg is not run again.
2. **The video asset was saved, but the run record was not advanced.** The retry finds the asset at the deterministic path, verifies the file and recorded digest, and advances the run without creating another asset.
3. **The run was finalized, but the worker did not mark its queue task successful.** A retry revalidates the final file and its SHA-256 and returns the existing asset.
4. **Ambiguous or damaged state.** Multiple matching assets, a missing completed output, a changed digest, or failed FFprobe validation stops recovery and requires operator investigation. The system does not silently overwrite or delete an artifact.

## Safety invariants

- Story approval and every source image's technical QA, integrity and publication-rights approval are rechecked before a render is started or recovered.
- Recovery only handles the local FFmpeg render task. It never resubmits Agnes or any other hosted generation task.
- Recovered output assets remain pending, with publication and training rights disabled. Technical FFprobe success is not creative, factuality or legal approval.
- The worker queue's idempotency key remains `production-render:{run_id}`; an existing succeeded or failed queue record is not silently replaced.
- If the deterministic MP4 exists but cannot be validated, it is preserved and recovery fails closed. An operator must inspect the file and decide how to proceed.

## Verification boundary

Automated tests use a synthetic file and a mocked FFprobe report to exercise crash recovery and duplicate protection. They verify control flow and persistence, not that a real MP4 is playable. Real production acceptance still requires FFmpeg, FFprobe, a real render, playback review, and human rights/factuality approval.
