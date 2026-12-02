# Northstar system-first architecture

**Status:** architecture baseline for continued implementation. This document describes the product system, not a deployment decision.

## Principle

Build Northstar as a runtime-independent media production and research system first. Android, PWA, APK, desktop, local server, cloud server, and hosting choices are clients or deployment targets considered later. No feature may depend on Termux or a specific host.

## System boundaries

### 1. MediaOS control plane
Owns products, verified product facts, campaigns, briefs, scripts, storyboards, production runs, approvals, assets, provenance, rights decisions, audit events, and final deliverable records. It coordinates work but should not contain provider-specific generation logic.

### 2. Production engine
Owns the repeatable media pipeline:
- brief intake and structured requirements
- fact-grounded concept and script generation
- storyboard and scene prompt planning
- image/video/audio generation through replaceable adapters
- asset validation and integrity checks
- editing, assembly, subtitles, audio and export
- technical QA, human creative review and rights review
- delivery package and production report

### 3. Provider adapter layer
Each provider is an isolated adapter with declared capabilities, input/output schemas, cost class, terms status, commercial-use status, supported formats, and explicit enablement gates. Unknown cost or rights means blocked. Provider-specific task IDs and polling must be persisted so jobs can resume.

### 4. Research Lab
Owns model registry, reproducible benchmark definitions, datasets and provenance, training/evaluation runs, checkpoints, hardware/runtime records, scorecards and model release decisions. Research artifacts must not silently enter commercial production. Training use of production outputs requires separate rights approval.

### 5. Asset and knowledge layer
Every source and generated artifact should have a stable ID, content hash, provenance, licence evidence, creation method, model/provider version, prompt/brief reference, QA report, and separate publication/training permissions. Facts used in scripts must retain their source evidence.

### 6. Workflow and operations
Long-running work must be represented as persisted state machines with idempotent operations, resumable tasks, bounded retries, explicit failure reasons, audit history, and human approval gates. A future worker may execute queued work, but the control plane must remain usable without choosing that worker's host today.

## End-to-end production lifecycle

1. Intake: create product/campaign brief and capture target audience, market, format, duration, objective, constraints and source evidence.
2. Editorial: generate multiple concepts, scripts and storyboards; check factual support and similarity; human approves one.
3. Preflight: check each required provider's availability, capability, terms, commercial rights, cost and user authorization. Fail closed on unknowns.
4. Generation: submit scene/image/video/audio tasks; persist provider task IDs; resume polling after interruption.
5. Post-production: normalize aspect ratio, dimensions, frame rate, loudness, subtitles, transitions and export settings.
6. QA: run media decode/technical checks, inspect every scene, check factual consistency, audio/subtitle sync, brand rules and accessibility.
7. Rights: review source and output rights independently; publication and training permissions are separate.
8. Delivery: produce final master, platform-specific variants, captions/subtitles, thumbnail, copy, provenance manifest and QA report.
9. Learning: record campaign performance only when data is supplied with appropriate permission; use it to inform future editorial decisions without automatically training on customer assets.

## System completion criteria

Northstar is not considered production-ready merely because its API or tests pass. A production workflow is accepted only when:
- a real brief can travel through the entire lifecycle;
- real provider output can be retrieved and resumed after interruption;
- deliverables decode and meet declared technical specifications;
- human review can inspect and approve/reject each material output;
- rights and provenance are traceable per asset;
- a complete delivery package and audit record can be exported;
- failure and recovery paths are tested;
- no unapproved provider, paid usage, publishing, or training action can occur.

## Implementation order

### Foundation hardening
- formalize domain schemas and lifecycle invariants;
- introduce a durable event/outbox abstraction for background work;
- make all production tasks resumable and idempotent;
- add structured logs, health/readiness checks and operational diagnostics;
- strengthen authentication/authorization before any non-local exposure.

### Production completeness
- create one canonical production brief and delivery-package schema;
- add source-evidence records and factuality review;
- add provider capability discovery and adapter conformance tests;
- implement export presets and delivery manifests;
- add human review screens and asset-level rejection/rework loops;
- add end-to-end fixtures for complete media packages.

### Research completeness
- define benchmark datasets and rights manifests;
- make benchmark evidence reproducible and independently verifiable;
- implement experiment tracking, checkpoint manifests and held-out evaluation;
- add model-card and release-gate generation;
- keep training and production permissions isolated.

### Client and deployment decisions — deliberately deferred
Only after the system lifecycle is complete should Northstar select its Android/PWA/native client, worker host, database service, deployment topology, backup strategy and operational security model. These decisions must not shape or constrain the domain model prematurely.

## Current verified boundary

The repository currently contains product/campaign/story records, a SQLite-backed repository, local production orchestration, image and video QA, gated Agnes workflows, a mobile-oriented dashboard, model registry/benchmark endpoints, and research experiments. Existing tests cover substantial local behavior and a simulated Agnes HTTP contract. They do **not** prove a real provider production run, full delivery-package acceptance, commercial rights, or production deployment. Continue to state these boundaries accurately.
