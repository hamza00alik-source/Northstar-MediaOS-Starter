"""Dependency-free byte-level statistical baselines for Northstar Mind."""
from __future__ import annotations

import math
from collections import Counter


def count_baselines(train: bytes, evaluation: bytes, alpha: float = 0.1) -> tuple[float, float]:
    """Return smoothed unigram and bigram cross-entropy in nats per byte."""
    if not train or len(evaluation) < 2:
        raise ValueError("Training corpus must be non-empty and evaluation needs >=2 bytes")
    if not math.isfinite(alpha) or alpha <= 0:
        raise ValueError("alpha must be finite and greater than zero")

    uni = Counter(train)
    bi = Counter(zip(train[:-1], train[1:]))
    context = Counter(train[:-1])
    vocab = 256
    total = len(train)
    uni_loss = 0.0
    bi_loss = 0.0

    first = evaluation[0]
    first_probability = (uni[first] + alpha) / (total + alpha * vocab)
    uni_loss -= math.log(first_probability)
    bi_loss -= math.log(first_probability)

    for previous, current in zip(evaluation[:-1], evaluation[1:]):
        uni_loss -= math.log((uni[current] + alpha) / (total + alpha * vocab))
        bi_loss -= math.log(
            (bi[(previous, current)] + alpha) /
            (context[previous] + alpha * vocab)
        )
    denominator = len(evaluation)
    return uni_loss / denominator, bi_loss / denominator
