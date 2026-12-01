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
6. Split train and validation by source/document before concatenation to reduce leakage. Use the source-level preparation script for serious evaluation.
7. Keep dataset version, manifest, source hashes, preprocessing version, training command, random seed, and checkpoint hash together.
8. Review generated samples for memorisation, privacy leakage, harmful content, factuality, and quality before any use.

## Candidate corpus pack

Three original AI-assisted Northstar editorial drafts are stored in `candidates/` for owner review:
- `northstar_storycraft_001.txt` — factual product storytelling.
- `northstar_production_002.txt` — short-form video production.
- `northstar_editorial_003.txt` — international buyer communication.

The project owner explicitly approved these three documents for internal Northstar model training on 2026-12-02. Their manifest rows now record `rights_status=approved` and `ml_training_permission=yes`, with the authorization scope limited to internal project training. This is a project-level authorization record, not a legal opinion, not a warranty of copyright status in every jurisdiction, and not permission to redistribute the documents or license them to third parties.

## Manifest

Use `corpus_manifest.csv` as the admission ledger. The candidate drafts are original project materials, not external source copies. Do not put copyrighted source text or private content in this repository. Store external source files outside Git unless their redistribution is explicitly permitted.

## Current state

Three original project documents are approved for internal training and hash-verified by the dataset preparation workflow. The first source-separated CPU experiment is configured to train a small research checkpoint and evaluate it on the held-out third document. This small corpus is only a smoke-scale research dataset; it cannot establish general language ability or production readiness. A successful CI run validates software tests, not model quality.
