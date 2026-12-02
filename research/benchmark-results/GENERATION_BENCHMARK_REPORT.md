# Northstar Mind v0.1 — generation benchmark report

Date: 2026-12-02  
Workflow: [Run 46730494829](https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46730494829)  
Artifact: [Download paired generations, review sheet and metrics](https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46730494829/artifacts/15531633299)

## Execution

- CPU-only PyTorch; CUDA was explicitly checked to be unavailable.
- 3 source-rotating folds × 3 seeds = 9 training/evaluation runs.
- 300 training steps per run.
- 3 fixed evaluation-only prompts per run: product storytelling, short-form video, and international buyer communication.
- 27 Northstar Mind outputs and 27 paired byte-level bigram outputs.
- The prompts were not added to the training corpus.
- Only the three previously approved Northstar documents were used.

## Held-out next-byte prediction

All systems were evaluated on the same held-out bytes within each fold. Lower is better.

| System | Mean nats/byte |
|---|---:|
| Northstar Mind trained Transformer | 3.040688 |
| Smoothed training unigram | 3.162191 |
| Smoothed training bigram | 2.731872 |
| Uniform 256-byte baseline | 5.545177 |

Northstar Mind beat the unigram and uniform baselines on average, and beat its untrained initialization. It lost to the bigram baseline in **all 9 of 9 runs**. Mean gap to bigram: **+0.308815 nats/byte**.

This is evidence that the neural model learned byte statistics, not that it understands language or writes better content.

## Generation inspection

A direct inspection of the saved outputs found that neither generator is currently usable:

- Northstar Mind generally repeats the prompt prefix and continues with malformed pseudo-words, fragments, and broken sentence structure.
- The bigram generator also produces incoherent fragments and does not provide a useful quality reference.
- Mechanical diagnostics (word count, unique-word ratio, repeated n-grams, replacement characters) are not editorial quality measures.
- The CSV contains blank 1–5 ratings for coherence, brief adherence, factual grounding, repetition, and editorial usefulness. No human rating has been fabricated or inferred.

Illustrative continuation from one Northstar Mind product-story sample:
`stistate taatiertiste materpry ond ote t stedoteriman ...`

## Decision

**Northstar Mind v0.1 is a functioning research/training prototype, not a production content generator.** Do not use its outputs for customers, marketing, scripts, or buyer communications. Do not claim that it can write useful stories. Do not increase model size based on these results.

The present training corpus consists of only three short internal documents. Each fold therefore trains on only one document; this is exploratory and cannot establish general language ability.

## Next research sequence

1. Preserve this result as the baseline; do not tune against or contaminate the held-out prompts.
2. Improve tokenization and the training recipe using only the already-approved corpus, and compare each change against the same unigram/bigram baselines.
3. Add a small integration test that exercises checkpoint loading, prompt generation, JSONL writing, and CSV writing end-to-end.
4. Keep the generation-review scores blank until an actual reviewer rates the paired outputs.
5. Before adding any new source to training, obtain explicit approval and record rights/provenance in the dataset manifest.
6. Only consider customer-facing use after a larger, diverse, rights-cleared corpus and independent human evaluation show repeatable quality.

## Reproducibility

The artifact contains:

- `mind_benchmark_results.csv` and `mind_benchmark_results.json`: all 9 runs and baseline metrics.
- `mind_generation_samples.jsonl`: exact prompts, paired outputs, hashes, seeds, and fold/source identifiers.
- `mind_generation_review.csv`: paired output review sheet with blank rating columns.

Artifact retention expires 2026-12-31. The repository workflow and source code remain the durable record.
