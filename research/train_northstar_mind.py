""""Train Northstar Mind from scratch on a rights-cleared UTF-8 text corpus.

Example:
  python research/train_northstar_mind.py train.txt --validation-corpus validation.txt --steps 2000

This script never downloads data or contacts a paid service.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

import torch

try:
    from .northstar_mind import MindConfig, NorthstarMind, save_checkpoint
except ImportError:  # Support direct execution from a source checkout.
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from research.northstar_mind import MindConfig, NorthstarMind, save_checkpoint


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("corpus", type=Path, help="Training split only")
    parser.add_argument("--validation-corpus", type=Path, help="Separate source-disjoint validation split")
    parser.add_argument("--output", type=Path, default=Path("research/models/northstar_mind.pt"))
    parser.add_argument("--steps", type=int, default=2000)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--block-size", type=int, default=128)
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--eval-interval", type=int, default=100, help="Evaluate the full validation split at this interval")
    args = parser.parse_args()

    if args.steps < 1 or args.batch_size < 1 or args.block_size < 8 or args.eval_interval < 1:
        parser.error("steps, batch-size and eval-interval must be positive; block-size must be at least 8")
    if not math.isfinite(args.learning_rate) or args.learning_rate <= 0:
        parser.error("learning-rate must be a finite number greater than zero")

    train_raw = args.corpus.read_bytes()
    if len(train_raw) < 2048:
        parser.error("Training corpus must contain at least 2,048 UTF-8 bytes")
    train_data = torch.tensor(list(train_raw), dtype=torch.long)

    if args.validation_corpus:
        val_raw = args.validation_corpus.read_bytes()
        val_data = torch.tensor(list(val_raw), dtype=torch.long)
    else:
        split = int(len(train_data) * 0.9)
        train_data, val_data = train_data[:split], train_data[split:]
        val_raw = bytes(val_data.tolist())

    if len(train_data) <= args.block_size + 1 or len(val_data) <= args.block_size + 1:
        parser.error("Training and validation splits must each exceed block-size + 1 bytes")

    torch.manual_seed(args.seed)
    device = torch.device("cpu")
    config = MindConfig(block_size=args.block_size)
    model = NorthstarMind(config).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate)

    def full_validation_loss():
        """Deterministic token-weighted loss over every validation byte."""
        model.eval()
        total_loss = 0.0
        total_tokens = 0
        with torch.no_grad():
            for start in range(0, len(val_data) - 1, config.block_size):
                end = min(start + config.block_size, len(val_data) - 1)
                if end - start < 2:
                    continue
                x = val_data[start:end].unsqueeze(0).to(device)
                y = val_data[start + 1:end + 1].unsqueeze(0).to(device)
                _, loss = model(x, y)
                count = x.numel()
                total_loss += loss.item() * count
                total_tokens += count
        if not total_tokens:
            raise ValueError("Validation corpus contains no evaluable next-byte targets")
        return total_loss / total_tokens

    def batch(source):
        ix = torch.randint(len(source) - config.block_size - 1, (args.batch_size,))
        x = torch.stack([source[i:i + config.block_size] for i in ix])
        y = torch.stack([source[i + 1:i + config.block_size + 1] for i in ix])
        return x.to(device), y.to(device)

    best_val_loss = float("inf")
    best_step = 0
    best_state = None
    for step in range(1, args.steps + 1):
        model.train()
        x, y = batch(train_data)
        _, loss = model(x, y)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        if step == 1 or step % args.eval_interval == 0 or step == args.steps:
            val_loss = full_validation_loss()
            print(f"step={step}/{args.steps} train_loss={loss.item():.4f} val_loss_full={val_loss:.4f}")
            if val_loss < best_val_loss:
                best_val_loss = val_loss
                best_step = step
                best_state = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}
                save_checkpoint(model, args.output, step)

    if best_state is None:
        raise RuntimeError("Training completed without a validation checkpoint")
    model.load_state_dict(best_state)
    metadata = {
        "model": "Northstar Mind",
        "version": "0.1.0",
        "training_device": "cpu",
        "seed": args.seed,
        "steps": args.steps,
        "best_validation_step": best_step,
        "best_full_validation_loss": best_val_loss,
        "validation_evaluation": "deterministic token-weighted full-split evaluation",
        "batch_size": args.batch_size,
        "block_size": args.block_size,
        "learning_rate": args.learning_rate,
        "architecture": {
            "vocab_size": config.vocab_size,
            "embedding_dim": config.embedding_dim,
            "heads": config.heads,
            "layers": config.layers,
            "dropout": config.dropout,
        },
        "training_corpus": {
            "path": str(args.corpus),
            "bytes": len(train_data),
            "sha256": hashlib.sha256(bytes(train_data.tolist())).hexdigest(),
        },
        "validation_corpus": {
            "path": str(args.validation_corpus) if args.validation_corpus else str(args.corpus) + " (90/10 tail split)",
            "bytes": len(val_data),
            "sha256": hashlib.sha256(val_raw).hexdigest(),
        },
        "rights_review": "Not asserted by this trainer; verify the dataset manifest separately.",
    }
    metadata_path = args.output.with_suffix(args.output.suffix + ".metadata.json")
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Saved best-validation CPU checkpoint from step {best_step}: {args.output}")
    print(f"Saved reproducibility metadata: {metadata_path}")


if __name__ == "__main__":
    main()
