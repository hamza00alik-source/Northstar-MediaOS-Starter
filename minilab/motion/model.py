"""Tiny CPU-only softmax classifier for abstract camera-motion features."""
from __future__ import annotations
import json
import math
from pathlib import Path

LABELS = ("static", "pan", "tilt", "zoom")
FEATURES = ("mean_dx", "mean_dy", "scale_change", "motion_energy", "horizontal_consistency", "vertical_consistency")

def _softmax(logits):
    peak = max(logits)
    exps = [math.exp(max(-60.0, min(60.0, x - peak))) for x in logits]
    total = sum(exps)
    return [x / total for x in exps]

class MotionClassifier:
    def __init__(self, weights=None, bias=None):
        self.weights = weights or [[0.0] * len(FEATURES) for _ in LABELS]
        self.bias = bias or [0.0] * len(LABELS)

    def probabilities(self, features):
        if len(features) != len(FEATURES):
            raise ValueError(f"expected {len(FEATURES)} features")
        if not all(math.isfinite(float(v)) for v in features):
            raise ValueError("features must be finite numbers")
        logits = [self.bias[c] + sum(w * float(x) for w, x in zip(self.weights[c], features)) for c in range(len(LABELS))]
        return dict(zip(LABELS, _softmax(logits)))

    def predict(self, features):
        scores = self.probabilities(features)
        return max(scores, key=scores.get), scores

    def save(self, path, metrics=None):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"name":"Northstar Motion Classifier","version":"0.1.0","task":"synthetic_camera_motion_feature_classification","features":FEATURES,"labels":LABELS,"weights":self.weights,"bias":self.bias,"metrics":metrics or {}}, indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if tuple(data["features"]) != FEATURES or tuple(data["labels"]) != LABELS:
            raise ValueError("model schema mismatch")
        return cls(data["weights"], data["bias"])
