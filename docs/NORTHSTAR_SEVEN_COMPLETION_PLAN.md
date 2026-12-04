# Northstar — seven completion areas

Status snapshot: 2026-12-04  
Branch: `feature/longform-timeline-compiler`

This document defines what “complete” means for the seven outstanding Northstar
areas. It separates software foundations that can be built and tested on free
CPU infrastructure from capabilities that require real model weights, suitable
hardware, provider terms, or a persistent service. A passing unit test is not
evidence of neural video quality.

## 1. Genuine neural video generation

**Foundation present:** provider-independent generation requests, model registry,
execution receipts, approval policy, and the local CPU renderer.

**Not complete:** no approved neural video model is integrated or running.
The available CPU renderer creates deterministic procedural motion graphics.
It is not a neural video generator. The candidate research shows that the
available open video models are large and accelerator-oriented; they are not a
credible promise for photorealistic CPU generation on an ordinary Android phone.

**Completion gate:** a named, legally reviewed checkpoint; verified model hash;
repeatable inference on an available device; retained MP4; resource/time record;
and human-reviewed output. No GPU, paid cloud, or hosted inference is silently
substituted for the user's CPU-first constraint.

## 2. Long-form production and character continuity

**Foundation present:** ordered long-form timeline compilation, shot packets,
predecessor links, character/costume/location continuity observations, clip
hash verification, and fail-closed assembly planning.

**Not complete:** automatic identity recognition across generated footage and
reliable long-form neural generation. The current continuity gate consumes
reviewer observations; it does not itself see or recognize a character.

**Completion gate:** a reference-backed character test set, frame-level identity
and costume measurements, cross-shot reports, and a human-reviewed multi-scene
sample with no unreported continuity failures.

## 3. Audio, dialogue, and lip-sync

**Foundation present:** offline eSpeak NG narration in the CPU queue sample,
timed captions, MP4 audio/subtitle stream verification, and rights-gated audio
attachment during finishing.

**Not complete:** expressive neural speech, speaker consistency, diarization,
phoneme/viseme alignment, and visual lip-sync. Basic offline narration is not
a substitute for these.

**Completion gate:** independently licensed voice assets, timestamped dialogue,
audio loudness/ducking checks, and a reviewed audiovisual sync report. Voice
cloning is out of scope without explicit voice-owner permission.

## 4. Automated visual inspection

**New implementation:** `mediaos/video_inspection.py` samples frames across a
video using FFmpeg and computes luminance, contrast, entropy, edge density and
coarse average-hash similarity. It flags likely black/flat/low-detail/repeated
samples for review. Unit tests cover metric bounds and hash distance.

**Not complete:** semantic understanding, object/character detection,
character re-identification, factual verification, or aesthetic judgment.
The signals are triage hints and cannot grant publication rights.

**Completion gate:** retain the sampled-frame report with the exact video hash,
then add separately evaluated vision models only after their weights, hardware,
license and test-set performance are reviewed.

## 5. Self-improvement and learning loop

**Foundation present:** persistent generation experiences, model revisions,
review feedback, dataset provenance, explicit training-rights fields, and
approval-gated training eligibility.

**Not complete:** an autonomous loop that turns feedback into a training set,
trains a model, evaluates it against held-out data, and safely promotes a better
revision. Human feedback is not automatically training permission.

**Completion gate:** owner-approved dataset entries; source-disjoint train/valid
splits; reproducible baseline; experiment receipt; regression checks; and
explicit approval before a model revision becomes active. No silent self-update.

## 6. Model registry and device runtime

**Foundation present:** Rust-first CPU renderer, SQLite durable queue, generation
contracts, fail-closed model registry, and Python legacy provider adapters.

**Not complete:** a verified neural model package for Android/Windows, resource
scheduler, signed model bundle, installer, or full Rust replacement of the
legacy Python control plane. Android/Termux is not yet a supported Agnes host.

**Completion gate:** clean install and repeatable offline smoke test on each
supported device class, with measured RAM, storage, CPU time, battery and
thermal behavior. Device-specific claims must be tested, not inferred.

## 7. Android/Windows Studio and shared project memory

**Foundation present:** responsive installable PWA, browser-local project storage,
character and shot planning, offline app shell, and JSON export/import.

**Not complete:** authenticated cross-device synchronization, reference-image
storage, model management, generation controls, and integrated Rust worker
dashboard. GitHub Pages can host the static app but is not a private sync
database.

**Completion gate:** independent phone and Windows installs, encrypted/authenticated
sync service with conflict handling, explicit backup/export, and a test proving
that edits on either device converge without requiring the devices to be
connected to one another.

## Delivery rule

The free CPU path may produce a complete, narrated, captioned, reviewed
motion-graphics video and a robust production record. It must never be described
as neural footage. Neural video, semantic continuity, neural speech/lip-sync,
and fully autonomous model improvement remain gated until their real models,
hardware, rights and measurable tests exist.

## Current verifiable artifacts

- CPU-only 24-second MP4 sample: see [CPU sample verification](CPU_SAMPLE_VERIFICATION.md).
- Long-form compiler and continuity/assembly implementation: see the Rust
  `longform`, `longform_assembly`, `shot_pipeline` and `shot_worker` modules.
- New sampled-frame visual inspection: `mediaos/video_inspection.py`.
- PWA constraints: see [app README](../app/README.md).
