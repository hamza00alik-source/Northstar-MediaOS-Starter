"""Deterministic CPU trainer; generated examples are synthetic, not real footage."""
from __future__ import annotations
import argparse
import random
from .model import MotionClassifier, LABELS, FEATURES

def make_example(label, rng):
    # Feature order: dx, dy, scale change, energy, horizontal consistency, vertical consistency.
    centers = {
        "static": (0.00, 0.00, 0.00, 0.02, 0.10, 0.10),
        "pan": (0.82, 0.03, 0.00, 0.62, 0.92, 0.12),
        "tilt": (0.03, 0.82, 0.00, 0.62, 0.12, 0.92),
        "zoom": (0.02, 0.02, 0.82, 0.66, 0.15, 0.15),
    }
    noise = 0.09
    return [max(-1.0, min(1.0, v + rng.gauss(0, noise))) for v in centers[label]]

def dataset(seed=20261202, per_class=240):
    rng = random.Random(seed)
    rows = []
    for label in LABELS:
        rows.extend((make_example(label, rng), label) for _ in range(per_class))
    rng.shuffle(rows)
    return rows

def train(steps=1200, learning_rate=0.08, seed=20261202):
    rows = dataset(seed)
    split = int(len(rows) * 0.8)
    train_rows, test_rows = rows[:split], rows[split:]
    model = MotionClassifier()
    for _ in range(steps):
        grad_w = [[0.0] * len(FEATURES) for _ in LABELS]
        grad_b = [0.0] * len(LABELS)
        for features, label in train_rows:
            probs = model.probabilities(features)
            for c, name in enumerate(LABELS):
                error = probs[name] - (1.0 if name == label else 0.0)
                grad_b[c] += error
                for j, value in enumerate(features):
                    grad_w[c][j] += error * value
        scale = learning_rate / len(train_rows)
        for c in range(len(LABELS)):
            model.bias[c] -= scale * grad_b[c]
            for j in range(len(FEATURES)):
                model.weights[c][j] -= scale * grad_w[c][j]
    correct = sum(model.predict(x)[0] == y for x, y in test_rows)
    accuracy = correct / len(test_rows)
    return model, {"train_examples":len(train_rows),"test_examples":len(test_rows),"steps":steps,"seed":seed,"test_accuracy":round(accuracy,6),"training_device":"cpu","dataset":"deterministic_synthetic_features","real_media_training":False}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--steps", type=int, default=1200)
    parser.add_argument("--output", default="artifacts/motion_classifier.json")
    args = parser.parse_args()
    model, metrics = train(steps=args.steps)
    model.save(args.output, metrics)
    print(metrics)
    if metrics["test_accuracy"] < 0.90:
        raise SystemExit("quality gate failed: held-out accuracy below 0.90")

if __name__ == "__main__":
    main()
