# Research Lab

This directory is intentionally separated from production code.

## Responsibilities
- maintain model cards and licence review records;
- benchmark candidate open-weight models;
- curate datasets with explicit training permissions;
- run reproducible experiments;
- register model versions and evaluation results.

## Proprietary prototypes
- **StoryScore v0.1:** interpretable supervised editorial scoring prototype. It is not a generative model and needs human-rated examples before fitting.
- **Northstar Mind v0.1:** tiny byte-level causal Transformer initialized from random weights. It includes CPU training, generation and checkpoint utilities. It is a research proof-of-concept, not a capable general-purpose language model.

See [Northstar Mind model card](NORTHSTAR_MIND.md) and [dataset governance](dataset/README.md).

## Training gate
No corpus is currently approved or bundled, and no Mind checkpoint has been trained. Before training, complete the dataset manifest and verify that each source explicitly permits the intended ML-training use. Do not treat public availability or a generic reuse licence as automatic training permission.

Install the optional training dependency and run locally on CPU:

```bash
pip install -e ".[training]"
python research/train_northstar_mind.py path/to/approved_corpus.txt --steps 2000
```

This small prototype can run on CPU, but useful language-model quality requires substantially more data, evaluation and compute than this starter model provides. No GPU provider, paid inference, or external model API is configured.
