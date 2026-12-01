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

## Dataset status and first experiment

Three original Northstar editorial documents have project-owner approval for internal model training. The dataset manifest records their approval scope. This authorization is limited to internal project training; it is not a legal opinion or permission to redistribute the documents or license them to third parties.

The first source-disjoint CPU experiment is complete. One document was used for training, one for validation and one for held-out evaluation. On the held-out document, trained Northstar Mind scored **3.438309 nats/byte**. A smoothed training unigram scored **3.143304**, and a smoothed bigram scored **2.711316** (lower is better). The neural model beat random initialization and the uniform-byte baseline, but did not beat either count-based baseline. This is a useful negative result: the pipeline ran, but this tiny neural model has not demonstrated an advantage.

Full method, limitations and reproduction command: [Northstar Mind model card](NORTHSTAR_MIND.md).

## Next training gate

Do not scale the Transformer yet. First obtain approval for a larger, diverse, rights-cleared corpus, preserve source-level train/validation/test separation, and repeat evaluation across multiple held-out sources and random seeds. Continue comparing against simple statistical baselines. Do not treat public availability or a generic reuse licence as automatic training permission.

Install the optional training dependency and run locally on CPU:

```bash
pip install -e ".[training]"
python research/train_northstar_mind.py path/to/approved_corpus.txt --steps 2000
```

This prototype can run on CPU, but useful language-model quality requires substantially more data, evaluation and compute than this starter model provides. No GPU provider, paid inference, or external model API is configured.
