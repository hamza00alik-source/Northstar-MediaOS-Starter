"""Compare Northstar Mind with untrained and count-based byte baselines.

All systems are scored on the same held-out bytes. Statistical baselines are
estimated only from the training corpus; the previous observed evaluation byte
is used as context for the next-byte bigram prediction.
"""
from __future__ import annotations

import argparse
import math
from collections import Counter
from pathlib import Path

import torch

try:
    from .northstar_mind import MindConfig, NorthstarMind, load_checkpoint
    from .evaluate_northstar_mind import evaluate
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from research.northstar_mind import MindConfig, NorthstarMind, load_checkpoint
    from research.evaluate_northstar_mind import evaluate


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

    # The first held-out byte has no preceding held-out context: use the
    # training unigram distribution for both baselines.
    first = evaluation[0]
    uni_loss -= math.log((uni[first] + alpha) / (total + alpha * vocab))
    bi_loss -= math.log((uni[first] + alpha) / (total + alpha * vocab))

    for previous, current in zip(evaluation[:-1], evaluation[1:]):
        uni_loss -= math.log((uni[current] + alpha) / (total + alpha * vocab))
        bi_loss -= math.log(
            (bi[(previous, current)] + alpha) /
            (context[previous] + alpha * vocab)
        )
    denominator = len(evaluation)
    return uni_loss / denominator, bi_loss / denominator


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("training_corpus", type=Path)
    parser.add_argument("evaluation_corpus", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--alpha", type=float, default=0.1)
    args = parser.parse_args()

    train = args.training_corpus.read_bytes()
    held_out = args.evaluation_corpus.read_bytes()
    trained = load_checkpoint(args.checkpoint, device="cpu")
    if len(held_out) <= trained.config.block_size:
        parser.error(f"Evaluation corpus must exceed {trained.config.block_size} bytes")

    trained_loss = evaluate(trained, held_out)
    torch.manual_seed(args.seed)
    untrained = NorthstarMind(MindConfig(**vars(trained.config)))
    untrained_loss = evaluate(untrained, held_out)
    unigram_loss, bigram_loss = count_baselines(train, held_out, args.alpha)

    print(f"evaluation_bytes={len(held_out)}")
    print(f"training_bytes={len(train)}")
    print(f"trained_northstar_nats_per_byte={trained_loss:.6f}")
    print(f"untrained_same_architecture_nats_per_byte={untrained_loss:.6f}")
    print(f"training_unigram_nats_per_byte={unigram_loss:.6f}")
    print(f"training_bigram_nats_per_byte={bigram_loss:.6f}")
    print(f"uniform_256_byte_nats_per_byte={math.log(256):.6f}")
    best_baseline = min(untrained_loss, unigram_loss, bigram_loss, math.log(256))
    print(f"best_baseline_nats_per_byte={best_baseline:.6f}")
    print(f"trained_minus_best_baseline_nats_per_byte={trained_loss - best_baseline:.6f}")
    print("Lower is better. All scores use the exact same held-out bytes.")


if __name__ == "__main__":
    main()
