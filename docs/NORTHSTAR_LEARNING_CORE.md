# Northstar Learning Core v0.1

The Learning Core is a persistent, Rust-native record of what Northstar tried, which engine/revision it used, what output was produced, how it scored, what a human said, and which improvements are worth testing.

## Implemented
- SQLite model registry with revision, task capabilities, license identifier, reference-image support, clip limits, runtime class, hardware hints and hosted-processing flag.
- Durable experience records with input/output fingerprints, model revision, prompt-template version, evaluator dimensions, human feedback, failure reason and rights status.
- Experiment proposals with baseline/candidate score, sample count, status and approval.
- Promotion gate: by default, at least five samples, at least three score points of improvement, and explicit human approval.
- Hosted-call authorization helper rejects hosted processing unless the specific job has approval.
- Duplicate experience IDs are idempotent.
- All state remains local in SQLite. No model call, training, external transfer, code mutation or publication occurs in this module.

## Self-improvement cycle
1. Record completed or failed work as an experience.
2. Aggregate comparable outcomes by task, model revision and prompt template.
3. Propose a measurable hypothesis when a recurring weakness appears.
4. Run a bounded experiment against a baseline.
5. Require sufficient sample count and measurable improvement.
6. Require human approval before promotion.
7. Keep previous model revisions available for rollback.

## Important boundary
This is a learning and governance substrate, not a self-modifying neural network. Persistent experience can improve routing and production decisions immediately. Actual model-weight learning requires a separately approved dataset, suitable training implementation and evaluation. No new dataset is authorized by this module.

## Next
Connect the shot pipeline to record experiences automatically; add comparable aggregation and provider capability adapters; then implement the Android and desktop clients over the same project schema.
