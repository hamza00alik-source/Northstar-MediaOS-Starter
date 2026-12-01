# Northstar — MediaOS + Research Lab

**Northstar is an internal working name only; public brand clearance is pending.**

An independent AI-native media and technology venture with two separated divisions:
- **Studios:** commercial media production and distribution.
- **Research:** model evaluation, dataset governance, fine-tuning experiments and future proprietary model development.

MediaOS is designed around replaceable model providers. It does not claim to own a video foundation model. Paid inference, GPU rentals, publishing, contracts and external commitments require explicit approval.

## Current milestone
A zero-cost starter scaffold. This is not a deployed service and does not yet generate videos.

## Local setup
Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn mediaos.api:app --reload
```

Open http://127.0.0.1:8000/docs

Run tests: `pytest`

## Principles
1. Provider-independent generation.
2. No silent paid usage.
3. Human approval before publishing or external commitments.
4. Rights and provenance recorded for assets and datasets.
5. Media production remains operational while research models are offline.
6. No stock footage in the initial content strategy.

## Status
Scaffold only. No provider credentials, paid services, GPU infrastructure or public publishing are configured.
