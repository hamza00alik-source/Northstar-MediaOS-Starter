"""Northstar Mind v0.1: tiny byte-level causal language model.

A research prototype trained from scratch. CPU-compatible; quality depends entirely
on the size, quality and rights status of the training corpus.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F

@dataclass
class MindConfig:
    vocab_size: int = 256
    block_size: int = 128
    embedding_dim: int = 128
    heads: int = 4
    layers: int = 2
    dropout: float = 0.1

class NorthstarMind(nn.Module):
    def __init__(self, config: MindConfig | None = None):
        super().__init__()
        self.config = config or MindConfig()
        c = self.config
        if c.embedding_dim % c.heads:
            raise ValueError("embedding_dim must be divisible by heads")
        self.token_embedding = nn.Embedding(c.vocab_size, c.embedding_dim)
        self.position_embedding = nn.Embedding(c.block_size, c.embedding_dim)
        layer = nn.TransformerEncoderLayer(
            d_model=c.embedding_dim, nhead=c.heads,
            dim_feedforward=4*c.embedding_dim, dropout=c.dropout,
            batch_first=True, activation="gelu", norm_first=True,
        )
        self.transformer = nn.TransformerEncoder(layer, num_layers=c.layers,
                                                  enable_nested_tensor=False)
        self.norm = nn.LayerNorm(c.embedding_dim)
        self.lm_head = nn.Linear(c.embedding_dim, c.vocab_size, bias=False)
        self.lm_head.weight = self.token_embedding.weight

    def forward(self, tokens: torch.Tensor, targets: torch.Tensor | None = None):
        batch, length = tokens.shape
        if length > self.config.block_size:
            raise ValueError("Sequence exceeds configured block_size")
        positions = torch.arange(length, device=tokens.device)
        x = self.token_embedding(tokens) + self.position_embedding(positions)[None, :, :]
        causal_mask = torch.triu(torch.ones(length, length, device=tokens.device,
                                             dtype=torch.bool), diagonal=1)
        x = self.transformer(x, mask=causal_mask)
        logits = self.lm_head(self.norm(x))
        loss = F.cross_entropy(logits.reshape(-1, logits.size(-1)), targets.reshape(-1)) if targets is not None else None
        return logits, loss

    @torch.no_grad()
    def generate(self, prompt: str, max_new_tokens: int = 160,
                 temperature: float = 0.8, top_k: int = 40) -> str:
        if temperature <= 0:
            raise ValueError("temperature must be greater than zero")
        self.eval()
        device = next(self.parameters()).device
        raw = prompt.encode("utf-8") or b" "
        ids = torch.tensor([list(raw)], dtype=torch.long, device=device)
        for _ in range(max_new_tokens):
            context = ids[:, -self.config.block_size:]
            logits, _ = self(context)
            logits = logits[:, -1, :] / temperature
            if top_k > 0:
                k = min(top_k, logits.size(-1))
                threshold = torch.topk(logits, k).values[:, [-1]]
                logits = logits.masked_fill(logits < threshold, float("-inf"))
            probs = F.softmax(logits, dim=-1)
            next_id = torch.multinomial(probs, num_samples=1)
            ids = torch.cat((ids, next_id), dim=1)
        return bytes(ids[0].tolist()).decode("utf-8", errors="replace")

def save_checkpoint(model: NorthstarMind, path: str | Path, step: int = 0):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    torch.save({"model": "Northstar Mind", "version": "0.1.0",
                "config": asdict(model.config), "state_dict": model.state_dict(),
                "step": step}, path)

def load_checkpoint(path: str | Path, device: str = "cpu") -> NorthstarMind:
    checkpoint = torch.load(path, map_location=device, weights_only=True)
    model = NorthstarMind(MindConfig(**checkpoint["config"]))
    model.load_state_dict(checkpoint["state_dict"])
    model.to(device).eval()
    return model
