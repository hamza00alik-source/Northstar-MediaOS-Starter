# Northstar StoryScore v0.1

Northstar's first proprietary, trainable model component. It is a small supervised
regression model that estimates editorial story quality from transparent text
features. It runs on CPU and uses only the Python standard library.

## What it is — and is not

- **Is:** Northstar-authored feature extraction, training code, model format and inference.
- **Is not:** a generative LLM, a video diffusion model, or a factuality detector.
- It does not generate scripts. It ranks/detects editorial signals to help the
  Studio choose which drafts deserve human review.
- The initial feature set is deliberately interpretable and conservative.

## Train only on reviewed examples

Create a CSV with columns `text,rating`. Ratings must be human editorial scores
from 0 to 100. Use examples you own or have permission to use. Do not scrape
copyrighted scripts or import unlicensed datasets. Do not fabricate labels.

At least 20 reviewed examples are required by the trainer; 100–500 diverse examples
are a more useful first experiment. Keep a separate held-out evaluation set before
claiming quality improvements.

```bash
python research/train_story_model.py research/dataset/story_ratings.csv research/models/storyscore.json
```

## Inference

```python
from research.northstar_story_model import StoryScoreModel
model = StoryScoreModel.load("research/models/storyscore.json")
print(model.predict("Your draft text here"))
```

## CPU and GPU

Training is pure Python and CPU-only. No GPU, cloud account, API key or paid service
is required. Runtime grows with dataset size and training epochs, but this model is
small enough for ordinary computers.

## Next research gates

1. Collect a consented, rights-cleared editorial dataset.
2. Define a consistent rating rubric and double-rate a subset.
3. Add train/validation split, MAE and baseline comparisons.
4. Measure performance by product category and target market.
5. Only then decide whether to fine-tune a small language model for generation.
