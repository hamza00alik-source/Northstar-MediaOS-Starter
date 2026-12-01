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
