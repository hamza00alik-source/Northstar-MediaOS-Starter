# Northstar Mind v0.1 — from-scratch language-model experiment

Northstar Mind is the first generative model architecture in the Research Lab.
It is a small byte-level causal Transformer implemented in PyTorch and initialized
from random weights. It is not a wrapper around Agnes or a hosted LLM.

## CPU-only and honest limitations

- Training script explicitly selects CPU; no CUDA/GPU is required.
- No API key, model download, cloud account or paid inference service is used.
- This is a tiny research model, not a competitive assistant or foundation model.
- A small corpus will produce weak, repetitive, sometimes incoherent output.
- It learns byte sequences, not verified facts; generated claims must be checked.
- CPU training time depends on hardware, corpus, batch size and step count.

## Data governance

Only use text you wrote, public-domain text, or material whose licence/permission
has been reviewed and explicitly permits the intended machine-learning training.
Keep a completed source/licence manifest alongside the corpus. Do not use scraped
commercial scripts, private customer data or material with unclear rights. The
repository deliberately does not ship a training corpus. See dataset/README.md.

## Install and train

Install the optional training dependency:

```bash
pip install -e ".[training]"
```

Prepare a UTF-8 corpus of at least 2 KB from approved sources. The v0.1 trainer
reserves the final 10% of bytes as a simple validation tail. This split is only
a prototype convenience; for serious research, prepare a source-level split so
related passages cannot leak between training and evaluation.

```bash
python research/train_northstar_mind.py path/to/approved-corpus.txt --steps 2000
```

The trainer saves a checkpoint under research/models/ and prints training and
validation loss. This is a demonstration run, not proof of useful language ability.

## Held-out evaluation

Keep an independent evaluation corpus that was not used for training or validation.
Evaluate it with:

```bash
python research/evaluate_northstar_mind.py research/models/northstar_mind.pt path/to/held-out-corpus.txt
```

The report includes byte-level cross-entropy, bits per byte and perplexity, with
a uniform-byte baseline. Compare models only on the exact same held-out corpus.
Metrics do not replace human review for usefulness, factuality, memorisation,
privacy leakage, safety or editorial quality.

## Generate

```python
from research.northstar_mind import load_checkpoint
model = load_checkpoint("research/models/northstar_mind.pt")
print(model.generate("A story about Himalayan pink salt:", max_new_tokens=200))
```

The prompt is byte-tokenized as UTF-8. Output may contain replacement characters
because arbitrary byte generation is not guaranteed to form valid UTF-8.

## Research gates before production use

1. Train only on documented, rights-cleared data.
2. Report independent held-out metrics and compare a simple baseline.
3. Inspect generations for memorisation, toxicity, repetition and factual errors.
4. Expand architecture/data only after reproducible evaluation justifies it.
5. Do not integrate into customer-facing production until human evaluation passes.

## First reproducible CPU experiment (2026-12-01)

The first source-disjoint experiment used the three owner-approved Northstar
editorial documents: one for training, one for validation, and one for held-out
evaluation. The CPU workflow trained for 100 steps from random initialization.
The held-out document contained 4,164 bytes; the training document contained
4,300 bytes.

Measured cross-entropy on the exact same held-out bytes (nats per byte; lower
is better):

| System | Nats/byte |
|---|---:|
| Trained Northstar Mind | 3.438309 |
| Untrained same architecture | 85.838475 |
| Smoothed training unigram | 3.143304 |
| Smoothed training bigram | 2.711316 |
| Uniform 256-byte baseline | 5.545177 |

Northstar Mind learned useful byte-sequence statistics relative to random
initialization and the uniform baseline, but it did **not** beat the unigram
or bigram baselines. The bigram baseline was better by 0.726993 nats per byte.
This is a negative result for the claim that the current neural model is the
best predictor on this tiny corpus; it is not a failure of the training
pipeline.

Reproduce the comparison after training with:

```bash
python research/compare_mind_baselines.py \
  research/models/northstar_mind_first_experiment.pt \
  research/data/prepared/train.txt \
  research/data/prepared/evaluation.txt --seed 42
```

Workflow run: https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46724173005

The checkpoint and prepared splits are preserved in the workflow artifact
(nominal 30-day retention): https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46724173005/artifacts/15527891523

This is a smoke-scale result from one small held-out document. It does not
establish general language ability, editorial quality, factuality, or
production readiness. The next research priority is a larger, diverse,
rights-cleared corpus and repeated source-disjoint evaluations—not a larger
Transformer.

## Multi-fold, multi-seed benchmark protocol

`research/run_mind_cross_validation.py` implements deterministic
leave-one-document-out evaluation. For each approved document, it uses that
document only for evaluation, a different approved document only for validation,
and the remaining document(s) for training. Every source is hash-verified
against the manifest before the fold files are written. The benchmark repeats
each fold across the requested random seeds and records per-run trained,
untrained, unigram, bigram and uniform-baseline losses in CSV form.

Run locally (after installing the optional CPU training dependency):

```bash
python research/run_mind_cross_validation.py --seeds 42 43 44 --steps 100
```

The GitHub Actions workflow runs the same three-fold, three-seed protocol on a
CPU-only runner and preserves checkpoints, split files, CSV results and summary
as a 30-day artifact. The workflow is exploratory: with only three small
documents, each fold trains on one document and evaluates on another. It is
useful for checking sensitivity to source choice and initialization, but is
not a substitute for a larger, diverse corpus.

The fold-construction unit tests verify source separation and hash enforcement.
The full workflow result must be inspected before drawing conclusions about
whether Northstar Mind beats the count-based baselines.

## First multi-fold, multi-seed result (2026-12-01)

The CPU workflow completed all 9 runs (3 held-out-document folds × 3 random
seeds; 100 training steps per run). Every fold kept training, validation and
evaluation source documents separate. The same held-out bytes were scored by
the trained model and all baselines.

Across the 9 runs:

| Metric | Mean nats/byte | Range |
|---|---:|---:|
| Trained Northstar Mind | 3.669344 | 3.444656–3.929483 |
| Smoothed bigram baseline | 2.733949 | 2.706036–2.763808 |
| Trained minus best baseline | +0.935395 | +0.738620–+1.197480 |

**Result: 0 of 9 neural runs beat the best baseline.** The best baseline was
the smoothed bigram in every run. The neural model did consistently beat the
untrained Transformer and uniform-byte baseline, so training is doing
something—but the simpler count model remains better at next-byte prediction
on this corpus.

This confirms the first result was not a one-fold anomaly. The present
Northstar Mind v0.1 architecture/training recipe is not yet justified as a
better byte-level language model than the statistical baseline. Do not scale
the Transformer based on these results. The data set remains only three
small documents, and 100 steps is a smoke-scale training budget.

Workflow run: https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46725798041

Artifact (9 checkpoints, metadata, source-disjoint splits, results.csv and
summary.txt; 30-day retention):
https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46725798041/artifacts/15530011567

Next research work should focus on expanding the approved corpus, testing
longer training and tuning against the count baselines, and evaluating actual
generation quality with a separate human-reviewed benchmark. Do not claim
general language ability from byte-level cross-entropy.
