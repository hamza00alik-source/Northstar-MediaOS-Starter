"""Evaluate a trained Northstar Mind checkpoint on a separate UTF-8 text file.

Reports byte-level cross-entropy, bits per byte and perplexity. The uniform
256-byte baseline is ln(256); this metric alone does not establish text quality.
"""
import argparse
import math
from pathlib import Path

import torch

try:
    from .northstar_mind import load_checkpoint
except ImportError:  # Support direct execution as a research script.
    try:
    from .northstar_mind import load_checkpoint
except ImportError:  # Support direct execution as `python research/evaluate_northstar_mind.py`.
    from northstar_mind import load_checkpoint


def evaluate(model, data: bytes, stride: int | None = None) -> float:
    """Return token-weighted next-byte cross-entropy over the full corpus.

    A stride smaller than the context length provides overlapping windows.
    Strides larger than the context are rejected to prevent silently skipping
    evaluation bytes.
    """
    ids = torch.tensor(list(data), dtype=torch.long)
    block = model.config.block_size
    stride = block if stride is None else stride
    if len(ids) <= block:
        raise ValueError(f"Evaluation corpus must exceed {block} bytes")
    if stride < 1 or stride > block:
        raise ValueError(f"stride must be between 1 and block_size ({block})")
    total_loss = 0.0
    total_tokens = 0
    model.eval()
    with torch.no_grad():
        for start in range(0, len(ids) - 1, stride):
            end = min(start + block, len(ids) - 1)
            x = ids[start:end].unsqueeze(0)
            y = ids[start + 1:end + 1].unsqueeze(0)
            _, loss = model(x, y)
            count = y.numel()
            total_loss += float(loss.item()) * count
            total_tokens += count
    if not total_tokens:
        raise ValueError("No evaluation tokens available")
    return total_loss / total_tokens


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("evaluation_corpus", type=Path)
    args = parser.parse_args()
    model = load_checkpoint(args.checkpoint, device="cpu")
    corpus = args.evaluation_corpus.read_bytes()
    if len(corpus) <= model.config.block_size:
        parser.error(f"Evaluation corpus must exceed {model.config.block_size} bytes")
    loss = evaluate(model, corpus)
    print(f"checkpoint={args.checkpoint}")
    print(f"evaluation_bytes={len(corpus)}")
    print(f"cross_entropy_nats_per_byte={loss:.6f}")
    print(f"bits_per_byte={loss / math.log(2):.6f}")
    print(f"perplexity={math.exp(min(loss, 80)):.6f}")
    print(f"uniform_256_byte_baseline_nats={math.log(256):.6f}")
    print("Note: compare only against baselines on the exact same held-out corpus.")


if __name__ == "__main__":
    main()
