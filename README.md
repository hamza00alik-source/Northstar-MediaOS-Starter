# Northstar — MediaOS + Research Lab

**Northstar is an internal working name only; public brand clearance is pending.**

An independent AI-native media and technology venture with two separated divisions:
- **Studios:** commercial media production and distribution.
- **Research:** model evaluation, dataset governance, fine-tuning experiments and future proprietary model development.

MediaOS is designed around replaceable model providers. It does not claim to own a video foundation model. Paid inference, GPU rentals, publishing, contracts and external commitments require explicit approval.

## Current milestone
MediaOS v0.2.0 includes persistent local SQLite storage, product and campaign records, story and production-job records, and provider policy checks. It is a development scaffold, not a deployed service and does not yet generate videos.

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

By default, the database is created as `mediaos.db` in the working directory. Set `MEDIAOS_DB_PATH` to choose another local path. No hosted database is provisioned.

## API resources
- `/products` — product knowledge records
- `/campaigns` — campaign planning records
- `/stories` — story ideas, optionally linked to a campaign
- `/jobs` — production job records
- `/providers/{provider_id}/check` — cost, terms and commercial-rights policy gate

## Principles
1. Provider-independent generation.
2. No silent paid usage.
3. Human approval before publishing or external commitments.
4. Rights and provenance recorded for assets and datasets.
5. Media production remains operational while research models are offline.
6. No stock footage in the initial content strategy.

## Current limitations
Authentication, multi-user access, schema migrations, automated story generation, provider integrations, video rendering and deployment are not implemented. SQLite supports this zero-cost local milestone; PostgreSQL can be added later without provisioning it now.

No provider credentials, paid services, GPU infrastructure or public publishing are configured.
