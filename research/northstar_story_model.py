"""Northstar StoryScore v0.1 — a small, CPU-only supervised quality model.

This is a narrow scoring model, not a text-generating language model.
It learns weights from human-rated story examples using pure Python.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable

FEATURE_NAMES = (
    "length_fit", "hook", "specificity", "factual_caution", "story_arc",
    "cta", "readability", "repetition_penalty", "unsupported_claim_penalty",
)
MODEL_VERSION = "0.1.0"


def extract_features(text: str) -> list[float]:
    text = (text or "").strip()
    words = re.findall(r"\b[\w'-]+\b", text.lower())
    sentences = [s for s in re.split(r"[.!?]+", text) if s.strip()]
    n = len(words)
    unique_ratio = len(set(words)) / max(n, 1)
    first = " ".join(words[:18])
    cta_terms = {"discover", "learn", "contact", "follow", "explore", "order", "ask", "visit"}
    caution_terms = {"may", "can", "often", "depending", "according", "verify", "source"}
    claim_terms = {"best", "purest", "world's", "guaranteed", "number one", "100%", "cures"}
    arc_terms = {"because", "but", "therefore", "so", "however", "then", "finally"}
    hook = float(any(x in first for x in ("imagine", "did you know", "why", "what makes", "from", "hidden")))
    specificity = min(sum(ch.isdigit() for ch in text) / 4.0, 1.0)
    caution = min(sum(1 for w in words if w in caution_terms) / 2.0, 1.0)
    arc = min(sum(1 for w in words if w in arc_terms) / 3.0, 1.0)
    cta = float(any(w in cta_terms for w in words[-25:]))
    readability = 1.0 if 6 <= (n / max(len(sentences), 1)) <= 24 else 0.5
    repetition = max(0.0, 1.0 - unique_ratio) * 2.0
    unsupported = min(sum(1 for term in claim_terms if term in text.lower()) / 2.0, 1.0)
    length_fit = max(0.0, 1.0 - abs(n - 100) / 140.0)
    return [length_fit, hook, specificity, caution, arc, cta, readability, repetition, unsupported]


class StoryScoreModel:
    def __init__(self, weights: list[float] | None = None, bias: float = 50.0, trained: bool = False):
        self.weights = list(weights or [0.0] * len(FEATURE_NAMES))
        self.bias = float(bias)
        self.trained = bool(trained)
        if len(self.weights) != len(FEATURE_NAMES):
            raise ValueError("Invalid model weight count")

    def predict(self, text: str) -> dict:
        if not self.trained:
            raise RuntimeError("StoryScore has not been trained on human-rated examples yet")
        features = extract_features(text)
        raw = self.bias + sum(w * x for w, x in zip(self.weights, features))
        score = max(0.0, min(100.0, raw))
        return {
            "model": "Northstar StoryScore",
            "version": MODEL_VERSION,
            "score": round(score, 2),
            "features": dict(zip(FEATURE_NAMES, [round(x, 4) for x in features])),
            "disclaimer": "Experimental editorial signal; not a factuality or publishability guarantee.",
        }

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps({
            "model": "Northstar StoryScore", "version": MODEL_VERSION,
            "feature_names": FEATURE_NAMES, "weights": self.weights, "bias": self.bias, "trained": self.trained,
        }, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "StoryScoreModel":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if tuple(data.get("feature_names", ())) != FEATURE_NAMES:
            raise ValueError("Model feature schema mismatch")
        return cls(data["weights"], data["bias"], data.get("trained", False))


def train(rows: Iterable[tuple[str, float]], epochs: int = 2500, learning_rate: float = 0.025,
          l2: float = 0.001) -> StoryScoreModel:
    """Fit a linear regression model with SGD; rows must be human-labelled."""
    samples = [(extract_features(text), float(score)) for text, score in rows]
    if len(samples) < 20:
        raise ValueError("At least 20 human-rated examples are required before training")
    if any(not 0 <= y <= 100 for _, y in samples):
        raise ValueError("Ratings must be between 0 and 100")
    weights = [0.0] * len(FEATURE_NAMES)
    bias = sum(y for _, y in samples) / len(samples)
    for _ in range(epochs):
        for x, y in samples:
            prediction = bias + sum(w * v for w, v in zip(weights, x))
            error = prediction - y
            bias -= learning_rate * error
            for i, value in enumerate(x):
                weights[i] -= learning_rate * (error * value + l2 * weights[i])
    return StoryScoreModel(weights, bias, trained=True)
