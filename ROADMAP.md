# Roadmap

## Milestone 0 — Foundation
Company/division specification, MediaOS domain model and API skeleton, provider contract with cost/permission gate, dataset provenance standards, automated tests.

## Milestone 1A — Persistent MediaOS core
Local SQLite persistence, products, campaigns, stories and production-job records. Complete as a development scaffold; hosted database and authentication remain gated.

## Milestone 1B — Story engine
Verified-fact-only deterministic story drafting, hook/script generation, timed storyboard shots, lightweight duplicate detection and draft persistence. Complete as a baseline engine; semantic quality and large-scale uniqueness need further work.

## Milestone 1C — Production preparation
Script editing and approval states, asset/reference management, provider registry, job checkpoints and rendering specification.

## Milestone 2 — First production cycle
One brief -> story -> storyboard -> approved assets -> narration/subtitles -> rendered MP4. Target 20–30 seconds. No manual per-scene prompt entry. The real Agnes HTTP adapter is now covered by a local simulated end-to-end contract test (submission, task polling, download, asset registration, idempotence and rights gate). This verifies integration mechanics only; the returned MP4-shaped bytes are synthetic. Real AI output, audio/video decoding, creative quality, commercial rights and a complete 20–30 second production remain unverified. See docs/PRODUCTION_VERIFICATION.md.

### Milestone 2A — Video-first finishing improvements

The scene-clip assembler now normalizes mixed source resolutions and frame rates
to a consistent portrait MP4 profile, supports burned-in script captions, and
can attach one rights-approved narration/music mix after verifying its stored
SHA-256 and byte size. Audio is padded to the video duration and encoded as
AAC; multiple approved mixes are rejected as ambiguous. A real FFmpeg/FFprobe
integration test creates two differently sized clips and a generated audio
fixture, assembles them, and verifies the final vertical video and audio stream.

Visual planning now carries framing, lens character, camera movement and
transition intent for each shot, plus stronger product-continuity and artifact
avoidance instructions. These are production directions, not proof that a
video model follows them. The full real AI 20–30 second portfolio production
is still outstanding; Agnes external generation remains disabled unless the
operator explicitly enables and confirms it, and final publication remains
rights-gated.

## Milestone 3 — Commercial validation
Portfolio, onboarding, campaign workflow, cost/time tracking, customer feedback and repeat business.

## Milestone 4 — Research Lab
Model/licence registry, benchmark suite, training-permitted dataset curation, reproducible experiments. StoryScore v0.1 and Northstar Mind v0.1 CPU prototype are implemented. The first source-disjoint, CPU-only training/evaluation experiment is complete on three owner-approved internal documents. The trained Transformer beats random initialization and the uniform-byte baseline, but loses to smoothed unigram and bigram baselines on the held-out document. The pipeline is verified; useful language-model capability is not. A source-rotating three-fold / three-seed benchmark completed 9/9 CPU runs at 300 steps each. The neural model beat the unigram and uniform-byte baselines on average, but lost to the smoothed bigram baseline in all 9 runs (mean gap +0.301267 nats/byte). This is a verified negative result; do not scale the Transformer yet. A controlled 18-run CPU learning-rate sweep (3 folds × 3 learning rates × 2 seeds, 150 steps) is now implemented in `research/run_mind_recipe_sweep.py` with a dedicated GitHub Actions workflow and test coverage. Results are pending CI execution; no winning recipe is claimed. Next gate: review the sweep and human-rated generation benchmark, then request explicit approval before expanding the rights-cleared corpus.

## Milestone 5 — Proprietary advantage
Product/style adapters, motion and camera-control experiments, private model serving. Foundation-model feasibility only after data, compute, talent and funding gates are met.


## Milestone 1D — BusinessOS foundation (in progress)

The first BusinessOS slice is implemented: customer and lead records, validated
lead-stage transitions, won-lead conversion, internal task tracking, quotation
drafts, invoice drafts and audit events. These records use the same local
SQLite repository and FastAPI control plane. New quotations and invoices are
draft-only; no message sending, contract execution, invoice issuance, payment
or money movement is implemented.

Next: opportunity/activity history, support tickets, delivery/supplier
milestones, finance ledger and management reporting. See
`docs/BUSINESS_OS_BLUEPRINT.md` for the full company architecture, agent
responsibilities, autonomy policy and capability gaps.
