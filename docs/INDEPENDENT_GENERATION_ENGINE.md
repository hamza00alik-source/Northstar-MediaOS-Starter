# Northstar independent generation engine — v0.1 contract

**Status:** Rust domain contract implemented; no model has been executed by this engine.

## Objective

Northstar must own the production control plane and remain independent of any
single video provider. Agnes is an optional adapter, not the engine's source
of truth. Open-weight model runtimes must be swappable without changing the
production workflow, benchmark rubric, rights controls or asset records.

## Implemented in this milestone

The Rust core now exposes `generation` contracts:

- Versioned generation request with request/model IDs, pinned model revision,
  modality, prompts, duration, dimensions, frame rate and optional seed.
- Input validation with bounded prompt length, duration, dimensions and FPS.
- Explicit local versus hosted runtime policy.
- Fail-closed model-enabled, generation-allowed and license-reviewed checks.
- Hosted inference additionally requires both external-generation confirmation
  and cost approval.
- A generation receipt records model revision, output SHA-256, size and media
  properties.
- A receipt does not grant publication or training rights.

The contract is deliberately runtime-neutral. It does not download weights,
spawn a process, call an API, or execute inference.

## Runtime adapter and worker protocol milestone

The Rust core now includes `generation_adapter`:

- A `GenerationAdapter` trait with runtime-kind and capability declarations.
- Central validation of model ID, modality, duration, resolution, FPS and seed support.
- Policy authorization is rechecked at the adapter boundary.
- Versioned JSON worker messages for generate, cancel and ping, with accepted,
  completed, failed and pong responses.
- Contract tests using a fake adapter; no inference backend is registered.

This defines a safe boundary for a separate local inference worker. It does not
yet spawn a process, transfer media files, download weights or execute a model.
A concrete CogVideoX worker remains the next implementation step after the
hardware smoke test confirms a viable free-GPU environment.

## First model experiment: CogVideoX-2B

CogVideoX-2B remains the first candidate for a free GPU feasibility test.
The prepared Kaggle notebook is a manual, single-shot smoke test only. It has
not been launched and its T4 compatibility is not established. A successful
single clip would not establish multi-shot consistency, daily throughput or
commercial readiness.

The experiment must capture:

- Exact model repository and immutable revision.
- License snapshot and intended-use review.
- Runtime, GPU type, available VRAM and peak allocated VRAM.
- Package versions, inference settings, seed and prompt.
- Load time, generation time, output duration, dimensions, FPS and file size.
- Output SHA-256 and FFprobe validation.
- Human review using the same Northstar benchmark rubric used for competing
  generators.

No automatic fallback to paid compute is allowed. If free GPU is unavailable
or inference fails, record the failure and stop.

## Engine architecture

```text
Production brief
      |
      v
Northstar story + visual plan
      |
      v
Versioned GenerationRequest
      |
      v
Policy gate (model / license / cost / consent)
      |
      v
Runtime adapter interface
      |--------------------|
      v                    v
Local open-weight       Optional hosted
model worker            provider adapter
      |                    |
      |--------------------|
               |
               v
       GenerationReceipt
               |
               v
  SHA-256 + FFprobe + visual QA
               |
               v
     Human review + rights gate
               |
               v
     Northstar FFmpeg finishing
```

## Next implementation sequence

1. Define a runtime adapter trait and explicit capability declaration.
2. Add an isolated local worker process protocol; never load large model
   dependencies into the MediaOS API process.
3. Add a CogVideoX worker prototype behind an opt-in feature and pinned
   environment. Keep the current manual Kaggle notebook as the first hardware
   feasibility check.
4. Persist request, execution and artifact provenance in the durable queue.
5. Add deterministic fixtures and contract tests for model/runtime adapters.
6. Run the first real model output experiment on free compute only after the
   user starts an available free GPU session; no paid fallback.
7. Compare against Agnes using matched prompts, duration, orientation and
   blinded human scoring. Do not claim superiority without measured results.

## Non-goals and safety

- This milestone is not a trained Northstar video foundation model.
- Rust contracts do not imply that the inference backend itself is Rust.
  Model-specific runtimes must be evaluated; a Python Diffusers worker may
  remain an isolated research adapter until a tested Rust runtime exists.
- No Agnes call, hosted inference, credential setup, paid compute, publishing,
  or model-training use of generated outputs is enabled by this change.
- Publication and training permissions remain false by default and require
  independent rights review.
