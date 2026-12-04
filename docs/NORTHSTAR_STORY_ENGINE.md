# Northstar Story & Character Engine — v0.1 foundation

## Goal
One cross-device production system for long-form stories and video, with persistent character identity and scene continuity. Projects must move between Android and laptop/desktop without losing the story bible, character references, shot plan, evaluation history, or asset provenance.

## Platform architecture
- Shared core: Rust domain library and versioned JSON project format. SQLite is the local index/cache; project manifests remain portable and exportable.
- Android: lightweight project editor, character bible, reference capture/import, screenplay and storyboard review, shot queue, render status, playback/review, and local CPU-friendly utilities. Heavy model inference is capability-gated, never assumed.
- Desktop/laptop: same Rust core and project format, with larger local model adapters when the machine actually meets published requirements, timeline assembly, batch rendering, and detailed review.
- Interchange: a project bundle contains a manifest, scripts, character/location/costume bibles, reference assets, shot plans, output assets, checksums, rights metadata, and evaluation records. No platform-specific absolute paths in the manifest.
- Offline-first: story and continuity metadata works locally. Hosted generation is an optional adapter and must be explicitly enabled per project/job.

## Long-form production method
A long video is a production graph, not a single prompt. Northstar breaks a script into acts, scenes, shots, and bounded generation jobs. Each shot receives a continuity packet containing immutable character identity and approved references; selected costume and intentional change event; location and time-of-day bible; previous shot ending frame and continuity notes where available; shot action, camera, lighting and dialogue; and engine capability/license constraints.
Northstar evaluates each output against the shot brief and continuity packet. Failed shots are flagged for review or retry; accepted shots are assembled in story order. A failed check never silently changes the canonical character identity.

## Character consistency policy
- Character identity is versioned and canonical; scene-level changes are explicit events.
- Keep approved front, three-quarter, profile, full-body, expression, costume and voice references where available.
- Separate identity from mutable properties such as costume, emotion, injury, hairstyle changes and age/time jumps.
- Reuse references on every shot; repeated text prompts alone are insufficient.
- Preserve predecessor links and record exact reference assets and model revision used.
- Record identity, costume, location and motion scores plus evaluator version.
- Character LoRA or another learned identity adapter is optional and only trained from user-approved, rights-cleared references.

## Engines: capability registry, not hard-coded promises
- Agnes: candidate hosted adapter for short clips and storyboard-to-video. Free availability and queue capacity can change; a free key and explicit external-processing approval are required. No unlimited-generation promise.
- Wan 2.2 / Wan Animate: candidate open-weight desktop engine. Animate supports reference-character motion/replace workflows; meaningful local inference requires suitable compute and storage. It is not a realistic CPU-only Android engine.
- ComfyUI: optional desktop workflow host for local models. It is orchestration software, not compute.
- Mobile initially manages projects, references, continuity and queues; it uses only engines that pass runtime/device capability checks.
Each model entry records exact revision, license, tasks, reference support, duration/resolution limits, memory requirements, audio support, runtime kind and external-processing approval.

## Learning loop
Record each shot's prompt-template version, engine/model revision, seed where supported, reference hashes, output hash, evaluator scores, human feedback, retry reason and disposition. Aggregate recurring failures and propose changes. Promote only after repeatable benchmarks beat the baseline. Never train on generated outputs or personal/reference assets without explicit rights and training approval. Never rewrite production code or alter canonical character identity autonomously.

## Current implementation
rust/northstar-core/src/story.rs provides typed character, costume, location, scene, shot, project and continuity-observation records; portable serde JSON; validation of IDs, references, costume assignments, scene/shot membership and shot predecessors; plus unit tests.
This is a foundation, not a finished video generator. It does not yet call Agnes/Wan, generate character sheets, evaluate pixels, synchronize projects, render a long film, or provide Android/desktop user interfaces. Those require subsequent adapters, media services, application shells and real end-to-end tests.

## Acceptance gates
1. A project serializes/deserializes on Android and desktop with the same schema version.
2. Character and asset references remain stable after project export/import.
3. Every shot is traceable to its character, costume, location, predecessor, model revision and reference assets.
4. A continuity failure is visible and cannot silently update the character bible.
5. Unsupported device/model combinations are rejected before generation.
6. Hosted providers are never called without explicit per-job external-processing approval.
7. Long-form assembly preserves shot order, audio timing, subtitles and output checksums.
8. Platform claims are verified on actual Android and desktop devices before release.