"""Train Northstar Mind from scratch on a rights-cleared UTF-8 text corpus.

Example:
  python research/train_northstar_mind.py corpus.txt --steps 2000 --output research/models/northstar_mind.pt

This script never downloads data or contacts a paid service.
"""
import argparse
from pathlib import Path
import torch
from northstar_mind import MindConfig, NorthstarMind, save_checkpoint

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("corpus", type=Path)
    parser.add_argument("--output", type=Path, default=Path("research/models/northstar_mind.pt"))
    parser.add_argument("--steps", type=int, default=2000)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--block-size", type=int, default=128)
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.steps < 1 or args.batch_size < 1:
        parser.error("steps and batch-size must be positive")
    text = args.corpus.read_text(encoding="utf-8")
    if len(text.encode("utf-8")) < 2048:
        parser.error("Corpus must contain at least 2,048 UTF-8 bytes")
    torch.manual_seed(args.seed)
    data = torch.tensor(list(text.encode("utf-8")), dtype=torch.long)
    if len(data) <= args.block_size + 1:
        parser.error("Corpus must be longer than block-size + 1 bytes")
    split = int(len(data) * 0.9)
    train_data, val_data = data[:split], data[split:]
    if len(val_data) <= args.block_size + 1:
        parser.error("Corpus needs a sufficiently large validation tail; add more text")
    device = torch.device("cpu")
    config = MindConfig(block_size=args.block_size)
    model = NorthstarMind(config).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate)
    def batch(source):
        ix = torch.randint(len(source)-config.block_size-1, (args.batch_size,))
        x = torch.stack([source[i:i+config.block_size] for i in ix])
        y = torch.stack([source[i+1:i+config.block_size+1] for i in ix])
        return x.to(device), y.to(device)
    for step in range(1, args.steps+1):
        model.train()
        x, y = batch(train_data)
        _, loss = model(x, y)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        if step == 1 or step % 100 == 0 or step == args.steps:
            model.eval()
            with torch.no_grad():
                vx, vy = batch(val_data)
                _, val_loss = model(vx, vy)
            print(f"step={step}/{args.steps} train_loss={loss.item():.4f} val_loss={val_loss.item():.4f}")
    save_checkpoint(model, args.output, args.steps)
    print(f"Saved CPU-trained Northstar Mind checkpoint: {args.output}")

if __name__ == "__main__":
    main()
