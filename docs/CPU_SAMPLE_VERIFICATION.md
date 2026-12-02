# CPU-only pink-salt sample verification

Date: 2026-12-02

## Build record

- Workflow: [Northstar CPU-only video sample](https://github.com/hamza00alik-source/Northstar-MediaOS-Starter/actions/runs/46890313427)
- Source commit: `6ad7efd3f70377e073b5924d3b233c104a1b5ffb`
- Runner: standard `ubuntu-latest` CPU runner; no GPU accelerator, CUDA or NVENC path.
- Durable task type: `production.cpu_render`
- Queue result: succeeded; task receipt persisted beside the MP4.

## Media validation

- Duration: 24.000 seconds
- Resolution: 640 × 960 portrait
- Frame rate: 24 fps
- Video: H.264 / libx264
- Audio: AAC, generated offline with eSpeak NG
- Captions: embedded MP4 `mov_text` subtitle stream
- File size: 1,221,715 bytes
- SHA-256: `5119b6a320ff4b84e9c75a766b19aa7d92e19e04dd0551fed39fe7c24abbfb89`

FFprobe confirmed the video, audio and subtitle streams. FFmpeg decoded the complete file without errors. Audio level analysis found non-silent narration (mean -21.9 dB, peak -1.7 dB). Captions were extracted from the MP4 and checked against the three scene time windows.

## Limitations and rights

This is a system proof and early motion-graphics prototype. The visuals are original procedural geometric crystal interpretations, not photorealistic AI footage or documentary footage of Khewra. The offline eSpeak NG voice is synthetic and basic. It requires creative review and visual refinement before it is portfolio-ready.

The task receipt marks the asset pending and records `publication_allowed=false`, `training_allowed=false`, and `rights_status=unreviewed`. Successful rendering does not approve factual claims, publication or model training.
