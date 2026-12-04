# Northstar Shot Packets and Job Lifecycle

This module converts a validated story shot into a provider-independent generation packet and defines a fail-closed job lifecycle.

## Shot packet
A packet carries project/scene/shot context, prompt, timing and aspect ratio, character identity and selected costume, location description, continuity rules, predecessor shot, and a checksum-verified asset manifest. Required character references, costume references, location references and shot references must be present, rights-reviewed and have a local URI before a packet can be built.

## Job lifecycle
`Draft → AwaitingApproval → Approved → Queued → Running → Succeeded/Failed`.

Generation and licence approvals are always required. Hosted jobs additionally require explicit per-job external-processing and cost approvals. Queueing requires an installed, eligible engine. Success requires an output URI and SHA-256 receipt. Candidate engines cannot be passed as eligible by the routing layer.

## Current boundary
This is a tested data and policy layer only. It does not invoke Agnes, Wan, ComfyUI, download weights, execute inference, persist jobs to SQLite, or generate a video. The caller must pass the actual routing decision and verified asset manifest. Asset URI resolution and hash recomputation belong to the storage/adapter boundary.
