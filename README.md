# Northstar — MediaOS + Research Lab

**Northstar is an internal working name only; public brand clearance is pending.**

An independent AI-native media and technology venture with two separated divisions: Studios (commercial media production) and Research (model evaluation, dataset governance, fine-tuning experiments and future proprietary model development).

MediaOS uses replaceable model providers and does not claim to own a video foundation model. Paid inference, GPU rentals, publishing, contracts and external commitments require explicit approval.

## Current milestone — v1.2.0
MediaOS adds conservative visual-signal inspection and resumable scene generation. Technical decoding remains separate from visual warnings and human approval. See docs/VISUAL_INSPECTION.md.

## Production orchestration
POST /orchestration/runs creates one local story draft, production job and visual prompt plan. Runs pause for human story approval. Advancing local stages does not call a provider. Read and advance runs through the orchestration endpoints.

## Asset quality and visual triage
- Images are decoded and checked for PNG/JPEG/WebP format, single-frame still image, dimensions (256–8192 px per side) and a 25 MB size cap.
- SHA-256, byte size, dimensions and shot number are persisted.
- Visual inspection flags near-uniform/low-contrast images, very low detail, almost-black/bright images, extreme aspect ratios and very few detected edges.
- Flags are triage hints only. They do not prove aesthetic quality, factual accuracy, correct product identity or publishability.
- Scene generation can resume by passing shot numbers already completed and persisted. Verify existing files and checksums before passing them. Provider retries remain disabled.
- Technical QA, visual triage, rights review and human creative approval remain separate.

## Local setup
Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn mediaos.api:app --reload
```

Open http://127.0.0.1:8000/dashboard or http://127.0.0.1:8000/docs. Run tests with pytest. Database defaults to mediaos.db; set MEDIAOS_DB_PATH for another local path.

## Provider safety
The Cloudflare FLUX.1 schnell adapter is integration code only, blocked by default and not exposed through an API route. No provider credentials or live generation are configured. No external provider requests or paid services are enabled.

## Limitations and security
The story engine is template-based, not a trained language model. Visual inspection uses basic image statistics, not a vision-language model. It cannot reliably detect wrong products, hallucinated scenes, text artifacts, brand misuse, factual errors or aesthetic problems. Human visual and rights review remain mandatory. The local renderer creates still-image motion graphics, not genuine AI-generated video.

The API has no authentication and must only be run in a trusted local environment; do not expose it to the public internet.
