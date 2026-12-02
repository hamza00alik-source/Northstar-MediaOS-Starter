# Rust production lifecycle domain

The `northstar_core::production` module is a pure, Rust-native state machine for the existing MediaOS production-run lifecycle. It mirrors the legacy Python stage strings using Serde snake_case names so persisted/API values can be compared without translation.

## Supported stages

- `story_approval_required`
- `visual_assets_required`
- `ready_to_render`
- `render_queued`
- `video_generation_partial`
- `video_generation_submitted`
- `video_generation_failed`
- `video_assembly_failed`
- `video_ready_for_rights_review`
- `video_ready_for_review`
- `cancelled`

## Safety rules represented in the domain

- Story rejection cancels the run; story approval is required before visual assets.
- Visual assets must be approved before the local render queue stage.
- External generation requires an explicit confirmation flag.
- Resuming partial external work is a distinct event and requires confirmation that existing provider task IDs are preserved. This is a state-machine contract; the provider adapter must still enforce scene-level idempotency and only submit missing scenes.
- Local render completion and external video completion lead to rights review, not publication.
- Output approval requires an approved rights decision with `publication_allowed=true`. Training permission is independent and is not required for publication.
- Failures and assembly retries are explicit. No retry or provider submission is executed by this module.

## Integration boundary

This module is not yet connected to the Python API, Rust API, database, worker, Agnes adapter or FFmpeg. It performs no I/O. It is a migration contract to be tested against versioned JSON and legacy transition fixtures before being wired into a Rust application service.

Run `cargo test --locked` in `rust/northstar-core` to exercise the state machine.
