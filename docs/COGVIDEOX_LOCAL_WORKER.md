# Local neural video generation — CogVideoX-2B

Northstar now has a real local inference adapter at `mediaos/cogvideox.py`.
It invokes the public `zai-org/CogVideoX-2b` checkpoint through Hugging Face
Diffusers and exports neural frames to an MP4. It does not call a hosted
inference endpoint or a paid API. The Northstar model registry permits local generation only;
publication and training permissions remain disabled and require separate review.

## Model facts

- Checkpoint: `zai-org/CogVideoX-2b`
- Model card: https://huggingface.co/zai-org/CogVideoX-2b
- Weight license shown on the model card: Apache-2.0
- Native profile: 49 frames at 8 fps (about 6.1 seconds), 480×720
- Prompt language: English; the model card documents a 226-token prompt limit
- This is text-to-video. It does not yet accept Northstar character reference
  images, so it is not the final character-continuity solution.

The model card's low-memory figures depend on Diffusers optimizations and
quantization. The authors warn that measurements were not validated on every
GPU architecture. These figures are not a promise that the model will run on a
CPU or phone.

## Install on Windows or Linux

Use Python 3.11 or newer in a dedicated virtual environment. From the repository
root:

```bash
python -m venv .venv
# Windows PowerShell:
.venv\\Scripts\\Activate.ps1
# Linux:
source .venv/bin/activate

python -m pip install -e ".[video-cogvideox]"
```

Install a PyTorch build compatible with the computer's CUDA driver if using an
NVIDIA GPU. The optional extra installs the runtime libraries, not the model
weights.

## Download the open weights and generate

The first run below explicitly permits downloading the checkpoint from Hugging
Face to the local cache. This is a direct model-weight download, not a remote
generation service:

```bash
python -m mediaos.cogvideox --download --device cuda --seed 42 --steps 50 --prompt "A cinematic tracking shot through a quiet pine forest at sunrise, realistic natural light, smooth camera movement"
```

The next run can be fully offline after the weights are cached; omit
`--download`:

```bash
python -m mediaos.cogvideox --device cuda --seed 42 --steps 50 --prompt "A cinematic tracking shot through a quiet pine forest at sunrise, realistic natural light, smooth camera movement"
```

Northstar writes an MP4 and a JSON receipt under `outputs/neural/`. The
receipt records the checkpoint ID/revision, prompt, seed, inference settings,
device, output size and SHA-256 digest. Existing output names are never
overwritten.

## CPU-only mode

CPU inference is an experimental fallback and is disabled by default because
this 2-billion-parameter diffusion model is extremely slow and memory-hungry
without an accelerator. Only try it on a high-memory Windows/Linux computer,
not an ordinary Android phone:

```bash
python -m mediaos.cogvideox --download --device cpu --allow-slow-cpu --steps 20 --prompt "A cinematic tracking shot through a quiet pine forest at sunrise"
```

This may take many hours or fail from RAM exhaustion. It is not a practical
phone workflow. Do not start it on a low-memory device.

## Android status

The current Android phone is not a supported CogVideoX-2B inference target.
The Northstar Android Studio can still plan projects and manage references, but
this model currently requires a Windows/Linux model worker with suitable
hardware. The Android device and Windows device do not need to be connected
directly; the existing encrypted manual project backup remains a separate
transfer mechanism. There is no automatic sync.

## Verification boundary

CI tests use a fake pipeline/export function to test policy gates, prompt limits,
output integrity, receipts and overwrite protection. CI does not download the
multi-gigabyte weights and does not claim to have generated a neural sample.
The model is considered hardware-verified only after a user device downloads
the weights, runs inference, and produces an MP4 that is inspected with
FFprobe and Northstar's visual-inspection tools.

## References

- Official model card and license: https://huggingface.co/zai-org/CogVideoX-2b
- Diffusers CogVideoX guidance and hardware notes:
  https://huggingface.co/docs/diffusers/training/cogvideox


## Local API endpoint

The local FastAPI control plane also exposes \`POST /local-models/cogvideox/generate\`.
It accepts loopback clients only and requires explicit confirmation. Example
request body:

\`\`\`json
{
  "prompt": "A cinematic tracking shot through a quiet pine forest at sunrise",
  "confirm_local_generation": true,
  "device": "cuda",
  "allow_download": true,
  "allow_slow_cpu": false,
  "seed": 42,
  "steps": 50
}
\`\`\`

Keep the API bound to localhost. The endpoint is not a remote generation
service, and it refuses requests from non-loopback clients.
