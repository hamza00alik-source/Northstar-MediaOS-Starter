# Northstar Mind dataset governance

Northstar Mind must not be trained on a corpus merely because it is publicly reachable.

## Admission requirements

Every source must have a manifest row and a human-reviewed rights decision before it enters a training corpus. Record the exact source URL or local provenance, author/publisher, retrieval date, licence or written permission, the relevant terms, intended ML-training permission, attribution requirements, and reviewer decision.

Accept only material that is:
- written by Northstar or supplied by its owner with explicit permission for model training; or
- clearly public domain in the relevant jurisdictions; or
- covered by a licence and terms that have been reviewed and explicitly permit the intended machine-learning use.

A public URL, a Creative Commons label, or permission to read/reuse text is not by itself proof that model training is allowed. Escalate ambiguous terms for legal review; exclude the source until resolved.

## Required workflow

1. Preserve an unchanged source copy and record its SHA-256.
2. Complete `corpus_manifest.csv`; one row per source, not one row per corpus.
3. Mark rights status `approved` only after a human has checked the actual licence/permission and any conditions.
4. Exclude rejected, pending, unclear, personal, confidential, or sensitive material.
5. Deduplicate exact and near-duplicate text; keep a record of transformations.
6. Split train and validation by source/document before concatenation to reduce leakage. The current v0.1 trainer uses a simple tail split, so it is suitable only for a controlled prototype; source-level splitting is required before serious evaluation.
7. Keep dataset version, manifest, source hashes, preprocessing version, training command, random seed, and checkpoint hash together.
8. Review generated samples for memorisation, privacy leakage, harmful content, factuality, and quality before any use.

## Manifest

Use `corpus_manifest.csv` as the admission ledger. Do not put copyrighted source text or private content in this repository. Store source files outside Git unless their redistribution is explicitly permitted.

## Current state

No training corpus has been approved or bundled. No Northstar Mind checkpoint has been trained. The template manifest is intentionally empty. A successful CI run validates the repository's existing tests, not model quality or training.
