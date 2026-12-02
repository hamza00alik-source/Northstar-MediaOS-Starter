# Northstar Mind — tokenizer ablation report

**Run:** GitHub Actions 46884029177  
**Commit under test:** `aba6be4ac0a1dbfe005763574aefa903e3b3fe4b`  
**Artifact:** `northstar-mind-tokenizer-ablation` (ID 15604357493)  
**Execution:** CPU only; 18 matched training runs and 27 BPE generations.

## Experimental controls

- Only the three explicitly approved, hash-verified internal Northstar editorial documents were used.
- Three source-held-out folds; each evaluation source was excluded from tokenizer learning and model training.
- Three matched seeds (42, 43, 44) per fold and tokenizer.
- Byte tokenizer (256 IDs) compared with training-split-only BPE (target vocabulary 320).
- Same model architecture, context length 64, 600 steps, batch size 4 and learning rate 0.002.
- Held-out cross-entropy is normalized per original byte, allowing comparison across tokenizers.

## Results

| Metric | Byte-level | BPE |
|---|---:|---:|
| Mean held-out nats / original byte | 2.546811 | 2.428521 |
| Matched seed/fold wins | 1 / 9 | 8 / 9 |

BPE minus byte mean gap: **-0.118290 nats per byte** (lower is better).

Mean BPE advantage by held-out fold:
- Editorial: -0.160447
- Production: -0.080815
- Storycraft: -0.113608

This is a promising tokenizer-level signal on this tiny corpus, not proof of general language competence. It is a single controlled experiment with only three short approved sources and three seeds.

## Generation quality review

The 27 BPE outputs were inspected. They remain malformed and are not usable scripts, product stories, or buyer messages. Example fragments include:

> “Create a concise 20-second vertical video script ... ORCThat mumoaby productshould conmentas dulairectirang ...”

The model often emits partially recognizable words and fragments, but does not reliably follow the prompt or produce coherent copy. Better held-out likelihood did not translate into production-ready generation.

## Decision

1. Keep BPE as the leading tokenizer candidate for further research.
2. Do **not** promote Northstar Mind as a Media Studio writer or autonomous business assistant.
3. Keep the three-source training-data restriction unchanged; no new sources were added.
4. Next work should focus on tokenizer correctness tests and a controlled architecture/training diagnostic, while preserving held-out-source evaluation and human review.
5. No GPU, Kaggle notebook, external model API, or paid service was used by this experiment.

## Artifact files

- `tokenizer_ablation_results.csv`
- `bpe_generation_samples.jsonl`
- `tokenizer_ablation_summary.json`
