# Northstar Shot Packets and Job Lifecycle

This module converts a validated story shot into a provider-independent generation packet and defines a fail-closed job lifecycle.

## Shot packet
A packet carries project/scene/shot context, prompt, timing and aspect ratio, character identity and selected costume, location description, continuity rules, predecessor shot, and a asset manifest with SHA-256 format checks. Required character references, costume references, location references and shot references must be present, rights-reviewed, have a local URI, and carry a well-formed SHA-256 value before a packet can be built. The packet builder also compares character-reference digests against the story bible. The storage layer exposes byte-level SHA-256 verification; callers must read the file bytes and invoke it before accepting each asset.

## Job lifecycle
`Draft → AwaitingApproval → Approved → Queued → Running → Succeeded/Failed`.

Generation and licence approvals are always required. Hosted jobs additionally require explicit per-job external-processing and cost approvals. Queueing requires an installed, eligible engine. Success requires an output URI and SHA-256 receipt. Candidate engines cannot be passed as eligible by the routing layer.

## Current boundary
This is a tested data and policy layer only. It does not invoke Agnes, Wan, ComfyUI, download weights, execute inference, persist jobs to SQLite, or generate a video. The caller must pass the actual routing decision and verified asset manifest. Asset URI resolution and hash recomputation belong to the storage/adapter boundary.
