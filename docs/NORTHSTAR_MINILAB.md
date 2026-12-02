# Northstar MiniLab

Northstar MiniLab is the CPU-first laboratory for designing, training, evaluating, compressing and packaging small specialist models for local inference.

## Non-negotiable constraints

- No GPU is required by the core training path.
- No paid API, hosted inference, subscription or cloud compute is required.
- Models are designed for local/offline execution.
- Rust is the preferred runtime and the first training implementation language.
- Device compatibility is measured by memory, latency, model size and supported operations; 'runs on any device' is a design target, not a guarantee of identical performance.
- Training data requires documented provenance and explicit permission.
- Only the three previously approved internal Northstar editorial documents are authorized for the existing text-model experiments. They are not image, audio or video training data.

## Current implementation

The Rust module `rust/northstar-core/src/minilab.rs` contains the first dependency-light training primitive: a deterministic, full-batch softmax linear classifier.

It supports model initialization from scratch, CPU gradient-descent training, input/label/config validation, prediction and accuracy measurement, JSON checkpoint serialization and restoration, and deterministic unit tests on a tiny separable synthetic dataset.

This is a deliberately small first building block. It is not a neural image, audio or video generator, and the toy accuracy test is not a real-world benchmark.

## Model development pipeline

1. Register a model family, intended task, architecture and target device tiers.
2. Register each dataset with provenance, licence/permission, hashes and split policy.
3. Train reproducibly on CPU with fixed seeds and recorded configuration.
4. Compare with simple baselines on held-out data.
5. Evaluate task quality, robustness, privacy/memorization, latency and peak memory.
6. Compress/quantize only after the uncompressed model passes quality gates.
7. Export a versioned checkpoint and model card.
8. Run offline compatibility tests on Android, low-memory laptop and desktop profiles.
9. Release only when evidence and limitations are documented.

## Initial model-family order

- Motion / shot-feature classification: smallest demonstrable media model.
- Image intelligence: lightweight image features and quality/classification tasks.
- Video understanding: shot boundaries, scene/shot classification and motion summaries.
- Audio intelligence: compact sound-event and speech-task models.
- Creative intelligence: small structured task models and retrieval/classification.
- Lightweight video generation: research track after motion representation and frame synthesis components are independently evaluated.

## Device tiers

Exact thresholds are to be established with measured target devices. Initial targets:

- Tier S (Android / low-memory): quantized models, small working set, bounded context, no mandatory network access.
- Tier M (ordinary laptop): CPU inference and small-batch training.
- Tier L (desktop): larger CPU experiments, parallel evaluation and model packaging.

A model must declare its minimum RAM, storage, architecture/runtime requirements and measured latency for each tested tier. Never infer compatibility from model file size alone.

## Acceptance rule

A successful compile or falling training loss is not sufficient. Each model must beat a transparent baseline on held-out data and pass a task-specific human or objective quality review before it is described as useful. Neural video generation is a separate, much harder capability and must not be conflated with procedural motion graphics.
