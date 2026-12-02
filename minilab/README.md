# Northstar MiniLab

Northstar MiniLab is the CPU-first, local-first laboratory for building small original specialist models.

## Non-negotiable constraints
- No GPU dependency.
- No paid APIs, hosted inference, subscriptions, or cloud compute requirement.
- Python standard library for the first reference trainer; Rust is the target runtime direction.
- Models must have explicit task boundaries, model cards, deterministic tests, and device/resource profiles.
- Offline inference is the default.
- No training data is added without explicit approval and rights review.

## First experiment: Northstar Motion Classifier v0.1
A small multiclass logistic-regression model trained from scratch on deterministic synthetic motion-feature vectors. It classifies four abstract camera-motion labels: static, pan, tilt, and zoom. It is a genuine trained model, but it is **not** a video generator and has not learned from real footage. The synthetic task validates the lab's training/checkpoint/evaluation/deployment loop before any approved real-media dataset is introduced.

## Run
```bash
python -m minilab.motion.train --steps 1200
python -m minilab.motion.predict --model artifacts/motion_classifier.json --features 0.85,0.05,0.02,0.01,0.03,0.02
python -m unittest discover -s minilab/tests -v
```

Training and inference use only Python's standard library and CPU. No network access is needed after checkout.
