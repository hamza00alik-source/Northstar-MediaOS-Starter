# Northstar video-model candidates

Research snapshot: 2026-12-02. This is a desk review of official repositories,
model cards and licenses. No model in this list has been downloaded or run by
Northstar in this project. All registry entries remain disabled by default.

## Decision summary

**First no-cost GPU experiment: CogVideoX-2B.**
It is the most plausible candidate for a small shared/free GPU experiment
because its official model card documents quantized Diffusers inference and
mentions T4/Colab-class execution as possible. It is still a short, low
resolution model (about 6 seconds, 8 fps, 720x480), and the low VRAM figures
are qualified by the authors as measurements on A100/H100 setups. A T4 or
Kaggle run must be measured rather than assumed.

**First higher-quality production candidate: Wan2.2-TI2V-5B.**
It supports both text-to-video and image-to-video at 720p/24fps, with Apache
2.0 code and weights in the official repository. The official single-GPU
instructions require at least 24GB VRAM with offload/precision options, so it
is not a phone/CPU model and is not a guaranteed free-runtime fit.

**Audio/video quality candidate: LTX-2.5.**
It supports synchronized audio/video and multi-shot workflows. Its official
quick start downloads roughly 66 GiB of components. The LTX-2.x Community
License permits commercial production without a paid license for entities
below USD 10 million annual revenue; entities at or above that threshold need
a paid commercial agreement. The license also has additional conditions, so
Northstar must preserve the exact license and re-review before enabling it.

**Not selected for Northstar's current global commercial pipeline: original
HunyuanVideo.**
The official license excludes the EU, UK and South Korea, restricts use to its
defined territory, and prohibits using its outputs to improve other AI models.
The original official README reports 45GB minimum GPU memory for 544x960x129f
and 60GB for 720x1280x129f. Those constraints make it a poor match for the
current zero-budget and future model-training goals. Do not infer that every
HunyuanVideo derivative has identical hardware requirements; review the exact
checkpoint and license separately.

## Comparison

| Model | Useful capability | Official compute evidence | License / commercial notes | Northstar disposition |
|---|---|---|---|---|
| CogVideoX-2B | Text-to-video; 6s, 8fps, 720x480 | Model card describes optimized Diffusers INT8 from 3.6GB and FP16 from 4GB, but those figures are not validated on every GPU; T4/Colab quantized use is described as possible | Apache 2.0 weights | First candidate for a free T4/Kaggle experiment; not yet tested |
| Wan2.2-TI2V-5B | Text-to-video and image-to-video; 720p, 24fps | Official instructions say at least 24GB VRAM with offload and CPU text encoder | Apache 2.0 repository license | Preferred higher-quality candidate when a suitable GPU worker is available |
| LTX-2.5 | Multi-shot video with synchronized audio/video | About 66 GiB model download in official quick start; LTX Desktop recommends 24GB+ NVIDIA VRAM, 32GB recommended, and 100GB+ storage | LTX-2.x Community License; paid agreement at USD 10M+ annual revenue | Strong future candidate; license and infrastructure review required |
| HunyuanVideo (original) | Text-to-video and image-to-video | Official minimum 45–60GB GPU memory depending on output size | Tencent Hunyuan Community License; excludes EU/UK/South Korea and forbids using outputs to improve other AI models | Not selected for current Northstar pipeline |

## Implementation implications

1. Keep model execution behind the existing provider/model registry and explicit
   confirmation gate. Do not enable a model merely because its repository is
   public.
2. Build the first adapter for CogVideoX-2B as an optional Diffusers worker,
   with dependency isolation, quantization options, deterministic seeds,
   checkpoint hashes, prompt/negative-prompt capture and output metadata.
3. Keep generation on an optional GPU worker. The Northstar API and FFmpeg
   finishing pipeline remain CPU-capable and must not require model weights to
   be installed.
4. Benchmark outputs using the same product brief, image references, duration,
   aspect ratio and human review rubric. Technical generation success is not
   equivalent to usable commercial creative.
5. Before publication, separately review the exact weights license, source
   asset rights, model output terms, and any customer/product trademark or
   likeness restrictions. Training permission is never inferred from
   publication permission.

## Official sources

- Wan2.2 repository and model instructions:
  https://github.com/Wan-Video/Wan2.2
- Wan2.2 license:
  https://github.com/Wan-Video/Wan2.2/blob/main/LICENSE.txt
- CogVideoX-2B model card and Apache 2.0 weight license:
  https://huggingface.co/zai-org/CogVideoX-2b
- CogVideoX model card hardware notes:
  https://huggingface.co/zai-org/CogVideoX-2b/blob/main/README.md
- LTX-2.5 repository and download instructions:
  https://github.com/Lightricks/LTX-2
- LTX-2.x Community License:
  https://github.com/Lightricks/LTX-2/blob/main/LICENSE-2_x
- LTX-2.5 model card:
  https://huggingface.co/Lightricks/LTX-2.5
- LTX Desktop hardware compatibility:
  https://github.com/Lightricks/LTX-Desktop
- HunyuanVideo original repository:
  https://github.com/Tencent-Hunyuan/HunyuanVideo
- HunyuanVideo original license:
  https://github.com/Tencent-Hunyuan/HunyuanVideo/blob/main/LICENSE.txt
