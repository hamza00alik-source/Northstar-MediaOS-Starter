# CogVideoX local worker

**Status:** executable worker implementation added; real GPU inference has not yet
been run or verified.

## Scope

`workers/cogvideox_worker.py` is a separate JSON-Lines process for the
CogVideoX-2B text-to-video checkpoint. It is not imported into the FastAPI
process. It currently supports one deliberately constrained profile:

- Model ID: `cogvideox-2b`
- Repository: `zai-org/CogVideoX-2b`
- Modality: text-to-video
- Output profile: 720x480, 8 FPS, 6 seconds
- 49 frames (8N+1 frame configuration)
- Optional fixed seed
- FFmpeg/FFprobe required for MP4 export and technical validation

The model repository and commit revision are explicit. The worker rejects
mutable branch/tag references and requires a 40-character commit hash.

## Fail-closed controls

The worker refuses to load the model unless both environment gates are set:

- `NORTHSTAR_ENABLE_LOCAL_INFERENCE=1`
- `NORTHSTAR_COGVIDEOX_LICENSE_REVIEWED=1`

The JSON request must independently declare local runtime, enabled model,
generation permission and reviewed license. Hosted runtime is always rejected.
The worker never calls Agnes or another network inference API. The model
checkpoint may be downloaded from Hugging Face when first loaded, so network
access is required for initial model acquisition unless the checkpoint is
already cached. No external generation API is involved.

Generated assets always report `publication_allowed=false` and
`training_allowed=false`. A generation receipt is not a rights approval.

The output directory defaults to `./northstar-generated` and can be changed
with `NORTHSTAR_OUTPUT_DIR`. Existing output paths are never overwritten.

## Isolated environment

Install a PyTorch build compatible with the machine's CUDA runtime using the
official PyTorch installation selector. Then install:

```bash
python -m pip install -r workers/requirements-cogvideox.txt
```

Install FFmpeg/FFprobe on the host and ensure both executables are on PATH.

## Worker protocol

Start the worker as a child process of a trusted supervisor:

```bash
NORTHSTAR_ENABLE_LOCAL_INFERENCE=1 \
NORTHSTAR_COGVIDEOX_LICENSE_REVIEWED=1 \
python workers/cogvideox_worker.py
```

Send one JSON object per line to stdin. The worker writes only protocol JSON
messages to stdout; diagnostic logs go to stderr. A generate message follows
the Rust `WorkerMessage::Generate` contract. The request must include a
pinned 40-character model commit hash. The response sequence is `accepted`
then either `completed` or `failed`.

The worker uses sequential CPU offload, VAE slicing and VAE tiling. This is a
memory-saving configuration and can be very slow. It deliberately refuses CPU
inference. It does not yet support I2V, cancellation during an active diffusion
step, multi-shot orchestration, retries, LoRA selection or automatic worker
restart.

## Supervisor boundary

`workers/supervisor.py` launches the worker as a child process without a shell,
passes one JSON request, enforces a bounded timeout, validates the accepted and
terminal protocol messages, confines the returned output path to the configured
artifact directory, checks file size and SHA-256, and independently runs
FFprobe. It rejects receipts that grant publication or training rights.

The supervisor is a standalone component and is not yet wired into the MediaOS
API or durable task queue. Its tests use a fake worker and synthetic bytes with
FFprobe mocked; they validate protocol and file-safety behavior, not playable
video generation.

## Hardware expectations and limits

The official model materials describe CogVideoX-2B as the entry-level
checkpoint and document memory-saving quantization for smaller GPUs, including
T4-class devices. However, reported memory numbers vary by precision, quantizer,
Diffusers version and optimization. The worker currently uses FP16 with
sequential CPU offload, not the TorchAO INT8 path. Therefore T4 success is
**not guaranteed**. Host RAM, disk space, CUDA/PyTorch compatibility and
runtime time limits may be the actual blockers.

The first free-GPU test must record GPU model/VRAM, host RAM, CUDA and package
versions, checkpoint revision, load time, inference time, peak VRAM, output
metadata and SHA-256. If the available free GPU cannot complete the test, stop
and record the failure; do not rent or switch to paid compute automatically.

## Tests

`tests/test_cogvideox_worker_contract.py` validates request bounds, immutable
revision format, local-only runtime, explicit opt-in, license gates, and
path-safe request IDs without importing PyTorch or downloading model weights.
These are contract tests, not proof that the model loads or generates video.

## References

- [Official CogVideoX-2B model card](https://huggingface.co/zai-org/CogVideoX-2b)
- [Official CogVideoX implementation and memory notes](https://github.com/zai-org/CogVideo)
- [Diffusers CogVideoX pipeline documentation](https://huggingface.co/docs/diffusers/main/api/pipelines/cogvideox)
