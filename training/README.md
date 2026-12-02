# Northstar model training workspace

This folder is an isolated research/training environment. It is **not imported by the Rust production runtime** and is not installed as a dependency of Northstar MediaOS.

## Recommended workflow

1. Use a hosted notebook with a GPU (Kaggle is the initial low-cost option when GPU quota is available).
2. Select a specific open-weight base model only after checking its license, commercial-use terms, training code, memory requirements, and export format.
3. Begin with a small LoRA/adapter fine-tune rather than training a foundation image/video model from scratch.
4. Validate the JSONL dataset manifest with `python training/validate_manifest.py data/manifest.jsonl`. Only assets explicitly marked `rights_status: approved` and `training_allowed: true` may enter the training set. The validator checks required fields, duplicate IDs, file paths, and SHA-256 hashes.
5. Keep checkpoints, run metadata, evaluation results, and dataset version identifiers together.
6. Export a model artifact plus its manifest. Northstar's Rust model registry will ingest only validated, explicitly approved artifacts.

## Kaggle setup

- Open a Kaggle notebook and enable GPU in notebook settings if your account has GPU availability.
- Clone this repository or upload the `training/` folder.
- Run `python training/check_environment.py` to inspect the available runtime.
- Install optional packages from `training/requirements-kaggle.txt` only when the selected training recipe needs them. Do not reinstall PyTorch blindly: use the CUDA-enabled build supplied by the notebook image.
- Copy `training/configs/lora.example.json` and fill in the chosen model and dataset paths.

The environment checker does not download models, upload data, spend paid credits, or start training. The manifest validator also runs locally and does not upload assets or start training.

## Initial model strategy

Northstar is a media company system with video as the primary production output. Start by evaluating image and video generation models separately. Use image LoRA as the first training proof because it is easier to validate with limited compute. Move to video adapter fine-tuning only after the selected model's official training recipe and GPU requirements are confirmed.

Do not claim that an adapter fine-tune creates a new foundation model. Record the exact base model, revision, license, training dataset version, method, hardware, and evaluation results.

## Rights and safety gates

- Unreviewed, restricted, or rejected assets must not be used for training.
- A publish approval is not a training approval; these are separate permissions.
- Do not scrape or add assets without documented rights.
- Keep provider credentials and model access tokens out of notebooks, commits, logs, and artifact manifests.
- Training must be explicitly started by an operator. It is never triggered by normal media production tasks.

## Boundary with Rust

Rust owns production orchestration, task queues, model registry contracts, validation, and inference integration where supported. This folder is a replaceable training workbench. A later Rust-native trainer can replace individual recipes without changing the artifact contract.
