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

## Multi-fold, multi-seed benchmark protocol and result (2026-12-02)

`research/run_mind_benchmark.py` runs a source-rotating three-fold benchmark.
Each of the three owner-approved documents is held out for evaluation once;
a different document is used for validation and the remaining document for
training. Each fold is repeated with seeds 42, 43 and 44. The current workflow
uses 300 training steps per run and CPU-only PyTorch. Source hashes and
manifest approval are checked before preparing each split.

Run locally (after installing the optional training dependency):

```bash
python research/run_mind_benchmark.py --seeds 42 43 44 --steps 300
```

The first completed benchmark executed all 9 runs successfully. Mean
cross-entropy across the 9 runs (nats per byte; lower is better):

| System | Mean nats/byte |
|---|---:|
| Trained Northstar Mind | 3.033139 |
| Smoothed training unigram | 3.162191 |
| Smoothed training bigram | 2.731872 |
| Uniform 256-byte baseline | 5.545177 |

The neural model beat the unigram and uniform baselines on average, and
substantially beat the untrained Transformer, but **lost to the bigram
baseline in all 9 of 9 runs**. Its mean gap to the bigram baseline was
+0.301267 nats/byte. Neural model means by held-out fold were:

| Held-out document | Neural mean | Bigram baseline | Gap |
|---|---:|---:|---:|
| northstar_editorial_003 | 2.953390 | 2.711601 | +0.241789 |
| northstar_production_002 | 3.102622 | 2.768366 | +0.334256 |
| northstar_storycraft_001 | 3.043405 | 2.715649 | +0.327756 |

**Conclusion:** the CPU training pipeline works and the neural prototype
learns from its training document, but the current byte-level Transformer
does not outperform a simple smoothed bigram predictor on this tiny corpus.
Do not increase model size on the basis of these results. The corpus is only
three short documents, and this is a next-byte prediction metric—not a
measure of story quality, factuality, or commercial usefulness.

The 9-run CSV and JSON metrics are preserved in the workflow artifact
(30-day retention):
https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46726576705/artifacts/15530591679

Benchmark workflow:
https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46726576705

The repository test workflow also passed on the latest code:
https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46726690465

Next research gate: do not add unapproved training sources. First improve the
benchmark methodology and training recipe against the fixed baselines, then
seek explicit approval before expanding the corpus. Separately build a
human-reviewed generation benchmark (coherence, brief adherence, factual
grounding, repetition and editorial usefulness) before considering this model
for any media-production role.

## Human-reviewable generation benchmark (2026-12-02)

The script `research/run_mind_generation_benchmark.py` generates three fixed,
evaluation-only prompts covering product storytelling, short-form video
scripts, and international buyer communication. For each trained fold/seed,
the harness records the Northstar Mind output and a transparent byte-level
bigram Markov baseline fitted only on that fold's training split.

It records the checkpoint and training-corpus SHA-256 hashes, seed, exact
prompt, full output, and simple mechanical diagnostics (output bytes, word
count, unique-word ratio, repeated four-gram ratio, and replacement-character
count). These diagnostics are not quality scores. The script also creates a
human-review CSV with blank 1–5 ratings for coherence, brief adherence,
factual grounding, repetition, and editorial usefulness for both systems.

Run independently:

```bash
python research/run_mind_generation_benchmark.py \
  research/models/northstar_mind.pt \
  path/to/the-exact-training-split.txt \
  --seed 42
```

The multi-fold benchmark invokes this harness for every fold/seed and
preserves:
- `mind_generation_samples.jsonl` — exact prompts, paired generations,
  reproducibility hashes, fold/source IDs and mechanical diagnostics.
- `mind_generation_review.csv` — paired outputs and blank human-rating
  columns for editorial review.

The three prompts are evaluation-only and are never ingested into training.
The Markov baseline is deliberately simple and is not a commercial text model.
No human quality score is claimed until a reviewer actually completes the
rating columns. The workflow uses CPU-only PyTorch and does not call Agnes,
external generation APIs, or paid services.


## Controlled training-recipe sweep: first result (2026-12-02)

The first 18-run CPU experiment completed successfully in GitHub Actions:
https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46812117242

It compared learning rates 0.0001, 0.0003 and 0.001 across three source-rotating folds and two seeds, using 150 training steps per run. Every fold used one approved source for training, one for validation and one untouched source for evaluation.

| Learning rate | Mean neural nats/byte | Mean bigram nats/byte | Mean gap |
|---|---:|---:|---:|
| 0.0001 | 5.633846 | 2.731872 | +2.901973 |
| 0.0003 | 3.313286 | 2.731872 | +0.581414 |
| 0.001 | 3.048069 | 2.731872 | +0.316197 |

The highest tested learning rate was best, but the neural model lost to the bigram baseline in all 18 runs. This is a negative result: no recipe is selected for production and no capability improvement is claimed.

The exact CSV and JSON are retained in the GitHub Actions artifact (expires 2027-01-01):
https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46812117242

## Next experiment: longer training with two training sources

The follow-up experiment improves the fold design. Each fold now uses two approved documents, each split deterministically into 90% training bytes and 10% validation bytes. The third approved document remains completely untouched for final evaluation. The validation segments are used only for checkpoint selection; statistical baselines are estimated only from training bytes.

The experiment is implemented in `research/run_mind_recipe_sweep.py` and runs six folds/seeds per learning rate: three held-out-source folds × two seeds. It tests learning rates 0.001 and 0.002 for 600 steps, for 12 total runs. Source hashes and manifest permissions are checked again before any data is admitted.

Run locally:

```bash
python research/run_mind_recipe_sweep.py \
  --seeds 42 43 --learning-rates 0.001 0.002 \
  --steps 600 --batch-size 4 --block-size 128
```

The automated workflow is `.github/workflows/northstar-mind-recipe-sweep.yml`. It uses CPU-only PyTorch, preserves JSON/CSV results as a 30-day artifact, and does not use Kaggle, a GPU, external inference, Agnes or paid services.

This is still a tiny-corpus diagnostic, not a general language benchmark. The three approved internal documents remain the entire training corpus. No additional sources have been added. A model-size increase or production use remains blocked until the model demonstrates robust held-out performance and passes human-reviewed generation evaluation.


## Longer two-source training sweep: measured result (2026-12-02)

The follow-up experiment completed successfully on GitHub Actions using CPU-only
PyTorch, with no Kaggle runtime, GPU, Agnes, external inference API or paid
service. Run: https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46814004293
Artifact (30-day retention):
https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46814004293/artifacts/15572560997

Protocol: 3 source-rotating folds × 2 seeds × 2 learning rates = 12 runs.
Each fold trained on 90% segments from two approved documents, used their
remaining 10% segments for validation, and kept the third approved document
untouched for final evaluation. Each run trained for 600 steps. Only the same
three owner-approved, hash-verified internal documents were admitted.

| Learning rate | Runs | Mean neural nats/byte | Mean bigram nats/byte | Mean gap | Neural wins |
|---|---:|---:|---:|---:|---:|
| 0.001 | 6 | 2.676963 | 2.620465 | +0.056498 | 0/6 |
| 0.002 | 6 | 2.616649 | 2.620465 | -0.003817 | 4/6 |

Across all 12 runs, the neural model beat the bigram baseline in 4 runs.
At learning rate 0.002, its mean score was marginally better than the bigram
baseline by 0.003817 nats/byte, but this tiny average difference across only
six runs is not sufficient evidence of a robust improvement. At learning rate
0.001 it remained worse. This is a promising experimental signal, not a
validated capability gain and not a production-ready recipe.

The experiment also confirms that longer training with two-source training
splits is a more useful setup than the earlier one-source/one-validation-source
fold. The next step is a repeatability check with more seeds and per-fold
analysis, followed by human review of paired generated samples. Do not promote
the checkpoint into Media Studio or customer-facing workflows on this result.

The output JSON and CSV are preserved in the workflow artifact. The temporary
per-run checkpoints were not retained; the experiment can be reproduced from
the committed code, manifest and approved source documents.



## Five-seed repeatability check (2026-12-02)

The repeatability workflow completed successfully:
https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46815932770
Artifact (30-day retention):
https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46815932770/artifacts/15573836397

Protocol: three held-out-source folds × five random seeds = 15 CPU runs,
learning rate 0.002, 600 steps per run. The same three approved and
hash-verified internal documents were used; no additional corpus sources.

| Learning rate | Runs | Mean neural nats/byte | Mean bigram nats/byte | Mean gap | Neural wins |
|---|---:|---:|---:|---:|---:|
| 0.002 | 15 | 2.616554 | 2.620465 | -0.003911 | 9/15 |

The model beat the bigram baseline in 9 of 15 runs, but the mean advantage
was only 0.003911 nats/byte. This is a small, mixed result, not a robust
statistical win or evidence of general language competence. The earlier
12-run experiment's marginal advantage was therefore not consistently
strong enough to establish a dependable improvement. Do not select this
checkpoint for production.

Next, investigate architecture and context-length choices under the same
source-held-out protocol, then evaluate actual paired generations with human
ratings. Corpus expansion remains blocked until the user explicitly approves
additional training sources.



## Context-length sweep: measured result (2026-12-02)

The 45-run context-length experiment completed successfully in GitHub Actions:
https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46851148351
The repository test workflow on the same commit also passed:
https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46851148375

Protocol: three held-out-source folds × five seeds (42–46) × three context
lengths (64, 128, 192) = 45 CPU runs. Each run used learning rate 0.002,
600 training steps and batch size 4. The same three owner-approved,
hash-verified documents were used. Two sources supplied deterministic 90/10
training/validation segments; the third remained untouched for evaluation.

| Context length | Runs | Mean neural nats/byte | Mean bigram nats/byte | Mean gap | Neural wins |
|---:|---:|---:|---:|---:|---:|
| 64 | 15 | 2.532531 | 2.620465 | -0.087934 | 14/15 |
| 128 | 15 | 2.616552 | 2.620465 | -0.003913 | 9/15 |
| 192 | 15 | 2.632397 | 2.620465 | +0.011932 | 5/15 |

Context length 64 is the strongest candidate in this controlled sweep. It
beats the training-only bigram baseline by 0.087934 nats/byte on average and
wins in 14 of 15 fold/seed runs. Longer contexts did not help under this
small-data, fixed-compute setup. This is evidence to investigate 64 further,
not proof that short context is universally better or that the model has
useful general language ability.

The 45-run JSON/CSV result artifact is retained until 2027-01-01:
https://api.github.com/repos/hamza00alik-source/Northstar-MediaOS-Starter/actions/artifacts/15589634089

Decision: keep the architecture and training defaults unchanged for now.
Use context length 64 as the leading experimental candidate for the next
generation-quality evaluation. Do not promote it to production or claim
customer-facing capability until paired outputs receive human ratings and
the advantage survives further independent checks. Training data remains
limited to the same three approved documents; no new source was added.

Next research gate: evaluate paired generations from the context-64 candidate
against the bigram baseline using the existing human-review rubric, then
investigate whether a compact subword tokenizer improves sample efficiency
without changing the approved corpus.
