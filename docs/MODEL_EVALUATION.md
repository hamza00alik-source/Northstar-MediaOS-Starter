# Northstar Model Evaluation Register

**Research snapshot:** 2026-12-01  
**Status:** Desk research complete; no model weights downloaded, no inference run, no GPU rented, no external service enabled.  
**Purpose:** Select commercially usable, technically testable model components for Northstar MediaOS without locking the platform to Agnes or any single provider.

> Engineering screening, not legal advice. Re-check the exact checkpoint card, license file, acceptable-use policy, hosted-service terms and territory restrictions before commercial deployment. Code license and model-weight license are separate.

## Important distinction: open source vs open weights

A public GitHub repository and downloadable weights do not automatically make a model fully open source. For Northstar, we record application code license and model-weight license separately. Apache-2.0/MIT checkpoints are the easiest starting point; community licenses such as Skywork, LTX and Hunyuan require their own commercial, territory and downstream-use review. A model may publish inference code and weights without publishing its complete training dataset or training pipeline. Do not describe every entry in this register as OSI-approved open source.

## Executive decision

1. Keep Agnes as one replaceable hosted workflow adapter, not the platform foundation.
2. Add a provider-neutral model registry and benchmark harness before adding more provider-specific code.
3. For video, prioritize **CogVideoX-2B** as the first low-memory, permissively licensed research candidate; **Wan2.2-TI2V-5B** as the stronger quality candidate when a 24GB GPU is available; **LTX-2.5** as a high-quality native audio/video candidate when a 32GB+ GPU is available and its community license fits the business.
4. Do not make HunyuanVideo-1.5 the global commercial default: its license excludes the EU, UK and South Korea, prohibits use of its outputs to improve other AI models, and requires downstream disclosures for third-party services.
5. Use **FLUX.1 schnell** and **Qwen-Image** as image-generation candidates; **Kokoro-82M** for English narration; **Qwen3** for story/research intelligence.
6. ComfyUI is a useful local execution/workflow layer, not a model and not a free hosted GPU. Its server API can accept workflows into a queue. The ComfyUI project is GPL-3.0; underlying model licenses still govern generated assets.
7. There is no verified, guaranteed, unlimited, zero-cost hosted video inference service in this review. Free demos/Colab sessions may have quotas, queue limits, changing access and separate terms.

## Model register

| Area | Candidate | Model / software license finding | Published hardware / execution facts | Northstar decision |
|---|---|---|---|---|
| Video | CogVideoX-2B | Model is Apache-2.0. Do not confuse with CogVideoX-5B, whose model weights use a separate CogVideoX license and require commercial registration. | Current Hugging Face Diffusers docs report about 12.5GB VRAM for optimized FP16 inference and 7.8GB for INT8 on the documented test setup; measurements are not validated across all GPU architectures. Sequential CPU offload can reduce memory below 4GB but is very slow. 720×480, about 6 seconds, 8fps. English prompt input. | **First free-GPU smoke-test candidate, not a 4GB model by default.** T4-class hardware may be suitable with the documented optimizations, but runtime and memory must be measured. |
| Video | Wan2.2-TI2V-5B | Official repo license is Apache-2.0. | T2V and I2V, 720p/24fps. Official single-GPU path calls for at least 24GB VRAM with offload/dtype/T5 CPU flags. Generates silent frames; narration must be a separate audio step. | **Primary quality candidate** when suitable GPU exists. |
| Video + audio | LTX-2.5 | Code is Apache-2.0; model weights use LTX-2.x Community License. Official model card says commercial/production use at no cost under the community license for entities under US$10M annual revenue; over that threshold needs paid agreement. Transfer of fine-tunes may need paid license. | Official docs specify minimum 32GB+ NVIDIA VRAM, 32GB system RAM and 100GB storage; recommended A100 80GB/H100. Native synchronized audio/video and multi-shot capabilities. | **High-quality candidate, hardware-gated.** Re-check license threshold and fine-tune clauses before deployment. |
| Video | HunyuanVideo-1.5 | Tencent Hunyuan Community License, not Apache. License territory excludes EU, UK and South Korea. It also prohibits using its output/results to improve another AI model. | 8.3B parameters; official minimum 14GB NVIDIA VRAM with offloading. T2V and I2V. | **Do not use as global Northstar default.** Could only be considered for territory-limited production after rights review; never feed its outputs into Northstar model training. |
| Video | CogVideoX-5B / 1.5-5B | Separate CogVideoX model license; commercial users must register and obtain the basic commercial license. | More capable than 2B; repo provides quantization paths and Colab notebooks, but memory/time varies substantially. | **Hold** until registration and license requirements are accepted. |
| Video | Wan2.2-T2V/I2V-A14B | Apache-2.0 repository/model release. | Official single-GPU path requires an 80GB GPU for A14B variants. | **Not a first test** for Northstar's no-GPU constraint. |
| Image | FLUX.1 schnell | Apache-2.0 model license. | 12B parameter image model; fast 1–4 step generation. Local hardware remains substantial despite few steps. | **Preferred permissive image candidate**, but not phone-local. |
| Image | Qwen-Image | Apache-2.0 model license. | Image generation and editing; strong text rendering and editing are key use cases. | **Second image candidate** for product scenes, posters and edits. |
| Speech | Kokoro-82M | Apache-2.0 weights. Check voice assets and any bundled voice files individually. | 82M-parameter TTS; lightweight relative to large speech models. | **Preferred English TTS test.** Do not assume Urdu is supported; evaluate target languages and voice quality. |
| Speech | Piper | Piper software is MIT; individual voice models have their own licenses. | Offline/local TTS, suitable for low-resource deployment where a suitable voice exists. | **Fallback/local TTS candidate**, voice-by-voice license review required. |
| Language | Qwen3 | Official open-weight models Apache-2.0. | Family includes small and large model sizes; supports local runtimes and fine-tuning toolchains. | **Preferred story/research assistant family.** Select a small checkpoint for CPU/low-memory experiments. |
| Language | Mistral 3 family | Official Mistral announcement states Apache-2.0 for 3B/8B/14B and Large 3 family. | Small dense variants are more practical than Large 3 for local deployment. | **Alternative LLM benchmark**, especially 3B/8B. |
| Workflow engine | ComfyUI | Application code GPL-3.0; this is not a model-weight license. | Local node-graph engine with HTTP/WebSocket API; /prompt validates and queues workflows. Supports multiple image/video/audio model families. | **Preferred optional execution layer** behind a MediaOS adapter. No hosted GPU included. |

## License and territory risk notes

### CogVideoX
- The official repository states the code and CogVideoX-2B model are Apache-2.0.
- CogVideoX-5B model weights use a separate license. Commercial use requires registration and a basic commercial license.
- Keep 2B and 5B as separate registry entries; never infer the license of one from the other.

### Wan2.2
- The official repository includes Apache-2.0 licensing.
- Confirm the exact checkpoint's Hugging Face/model card and any additional component licenses at deployment.
- Video output is silent in the core TI2V/T2V path; use a separately licensed TTS/audio model.

### LTX-2.5
- The repository's source code is Apache-2.0, but weights use the LTX-2.x Community License.
- Official model card states commercial and production use at no cost under the community license for entities below US$10M annual revenue; above that requires a paid commercial agreement.
- Fine-tune transfer may have separate fees/conditions. Recheck the license text before distributing fine-tuned weights.

### HunyuanVideo-1.5
- The community license defines the territory as worldwide except the EU, UK and South Korea.
- It prohibits using the model or its outputs/results to improve another AI model.
- If integrated into a service for third parties, required provider disclosures and notices apply.
- Because Northstar targets international markets, including potential European customers, do not enable this model in the general commercial pipeline.

### Output ownership
A model license may say the provider claims no ownership in outputs, but this does not guarantee that generated content is non-infringing, factually correct, or safe for every market. Northstar must retain provenance, product fact checks, human review and customer rights checks.

## Additional video candidates added in the second research pass

These candidates are now included in `research/model_registry.json`. They are desk-researched only and remain disabled.

| Candidate | License position | Hardware / capability | Northstar assessment |
|---|---|---|---|
| SkyReels-V2 1.3B Diffusion-Forcing | Skywork Community License; the project says commercial use is supported, but this is not Apache/MIT and the full terms need review. | Official README reports about 14.7GB peak VRAM at 540p for the 1.3B variant; supports long video extension and image-to-video workflows. | Worth a later GPU test; licensing terms need a separate legal review. |
| Step-Video-TI2V 30B | MIT license is shown by the official Hugging Face model card and repository code license; verify exact checkpoint artifacts. | 30B parameters; official inference examples rely on multi-GPU deployment, with more than four GPUs in the documented remote setup. | Not a practical first candidate for a low-cost experiment. |
| Mochi 1 | Apache-2.0. | 10B parameters; official implementation needs about 60GB VRAM on one GPU. ComfyUI optimizations may reduce this below 20GB, but this must be tested; initial preview is 480p. | Strong license simplicity, but not an entry-level hardware target. |

Sources: [SkyReels-V2 repository](https://github.com/SkyworkAI/SkyReels-V2), [Skywork Community License](https://github.com/SkyworkAI/Skywork/blob/main/Skywork%20Community%20License.pdf), [Step-Video-TI2V repository](https://github.com/stepfun-ai/Step-Video-TI2V), [Step-Video-TI2V model card](https://huggingface.co/stepfun-ai/stepvideo-ti2v), [Mochi repository](https://github.com/genmoai/mochi).

**Updated shortlist:** CogVideoX-2B remains the first low-memory test; SkyReels-V2 1.3B is the next interesting video candidate if a 16GB-class GPU runtime becomes available; Wan2.2-TI2V-5B remains the higher-quality 24GB comparison; LTX-2.5 remains the native audio/video comparison for 32GB+ hardware. Step-Video-TI2V and full Mochi are currently lower priority because of compute demands.

## What is genuinely free today?

| Option | No model/API bill? | What is still needed? | Status |
|---|---|---|---|
| Download and run on owned GPU | Yes, subject to license | Suitable NVIDIA GPU, RAM, disk, electricity and setup | Not currently available on Northstar's Android-only setup |
| Free hosted demo / public Space | Sometimes | Queue access, quotas, account, provider terms; availability can change | Not guaranteed; no unlimited inference claim |
| Free Colab session | Sometimes | Session allocation, quotas, runtime limits, compatible GPU and account terms | Potential experiment only; not a dependable production backend |
| ComfyUI | Software is free/open source | A computer and GPU for local model inference, plus separately licensed model weights | Workflow engine, not free compute |
| Agnes public Studio | Project offers a free shared queue as documented by its project | Queue availability and upstream service/model terms | Keep as one optional provider; no live Northstar call verified |
| Paid hosted GPU/API | No | Money and provider approval | Explicitly out of scope without user approval |

**Current zero-cost conclusion:** we can complete desk research, build the registry, implement test fixtures and prepare benchmark workflows without spending money. We cannot promise genuine AI video inference at zero cost until a free GPU runtime or free provider quota is actually available and verified.

## Standard benchmark: Himalayan pink salt product story

Use one fixed brief for every model and keep the source assets identical:

- Product: Himalayan pink salt from Pakistan.
- Objective: premium, accurate 20–30 second export-market brand story.
- Aspect ratio: 9:16 first; also test 16:9 if the model has orientation defects.
- Output plan: 4–5 scenes, each roughly 4–6 seconds.
- Visual constraints: recognizable pink salt crystals, realistic salt mine/processing/packaging imagery, no invented certifications, no fabricated export claims, no fake labels or logos.
- Narration: English master script; localized voice tests only where the TTS model explicitly supports the language.
- Do not claim health benefits or purity certifications unless supported by approved product evidence.
- No stock footage. Generated visuals must be labelled and reviewed as AI-generated where required.

### Scoring rubric

Score each dimension 1–5. Record raw outputs, prompts, seeds, model/checkpoint hash, runtime, settings and failures.

| Dimension | Weight |
|---|---:|
| Product identity and visual truth | 20% |
| Prompt adherence / scene intent | 15% |
| Motion realism and temporal stability | 15% |
| Scene continuity / subject consistency | 10% |
| Fine detail / artifact control | 10% |
| Audio and narration quality (if native) | 10% |
| Duration, resolution and orientation compliance | 5% |
| Runtime, memory and repeatability | 5% |
| Commercial license clarity | 10% |

Hard gates: reject any candidate with unresolved commercial rights, territory conflict, prohibited output-training restrictions for the intended research use, or unacceptable product hallucinations. Do not combine legal eligibility into a quality score that could be averaged away.

### Benchmark record fields

- candidate_id, model_name, exact_checkpoint, model_revision, weight_sha256
- code_repository, code_commit, model_card_url, license_url, license_review_date
- territory_allowlist, commercial_use_status, output_training_allowed
- runtime_environment, GPU_model, VRAM, system_RAM, disk, software_versions
- prompt, negative_prompt, seed, resolution, aspect_ratio, frames, fps, duration
- generation_time, peak_vram, peak_ram, output_file_sha256
- scores, reviewer_notes, defect_tags, result_status

## Implementation plan for MediaOS

### Phase A — safe registry (no provider execution)
- Add a versioned model registry with model, checkpoint, license, territory, runtime and modality metadata.
- Add fail-closed policy checks: disabled unless license status is approved, territory is allowed, and explicit run confirmation is present.
- Separate output_publication_allowed from output_training_allowed.
- Store the model/checkpoint revision and SHA-256 for every generated asset.
- Keep all provider flags off by default.

### Phase B — benchmark harness
- Store a fixed benchmark brief and prompts.
- Add a run record and scoring sheet.
- Support manual upload of benchmark outputs; do not download weights automatically.
- Record hardware and runtime measurements only when actually observed.
- Compare Agnes and local models using the same brief and human review.

### Phase C — adapters
- Implement ComfyUI as a generic local execution adapter only after an accessible local host is available.
- Keep Agnes as a separate adapter.
- Add direct model adapters only where ComfyUI cannot expose a required capability or where direct integration is materially more reliable.
- Never silently fall back to a different model or a paid endpoint.

## Immediate shortlist

1. **CogVideoX-2B** — first low-memory video proof-of-concept; Apache-2.0, but older and short/low-fps.
2. **Wan2.2-TI2V-5B** — video quality benchmark when 24GB VRAM is available; Apache-2.0, silent output.
3. **LTX-2.5** — compare native synchronized audio/video; requires 32GB+ VRAM and license threshold review.
4. **FLUX.1 schnell + Qwen-Image** — image-generation comparison.
5. **Kokoro-82M** — English narration test.
6. **Qwen3 4B/8B-class** — storywriter/research model comparison.
7. **ComfyUI** — investigate as execution/orchestration bridge, not as a generation model.

## Official sources checked

- LTX-2 repository and license: https://github.com/Lightricks/LTX-2
- LTX-2.5 model card: https://huggingface.co/Lightricks/LTX-2.5
- LTX system requirements: https://docs.ltx.io/open-source-model/getting-started/system-requirements/
- Wan2.2 repository: https://github.com/Wan-Video/Wan2.2
- Wan2.2 license: https://github.com/Wan-Video/Wan2.2/blob/main/LICENSE.txt
- Wan2.2 TI2V-5B model: https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B
- HunyuanVideo-1.5 repository: https://github.com/Tencent-Hunyuan/HunyuanVideo-1.5
- HunyuanVideo-1.5 license: https://github.com/Tencent-Hunyuan/HunyuanVideo-1.5/blob/main/LICENSE
- CogVideo repository: https://github.com/zai-org/CogVideo
- CogVideoX model license: https://github.com/zai-org/CogVideo/blob/main/MODEL_LICENSE
- FLUX.1 schnell model card: https://github.com/black-forest-labs/flux/blob/main/model_cards/FLUX.1-schnell.md
- Qwen-Image model card: https://huggingface.co/Qwen/Qwen-Image
- Qwen-Image license: https://github.com/QwenLM/Qwen-Image/blob/main/LICENSE
- Kokoro: https://github.com/hexgrad/kokoro
- Piper: https://github.com/rhasspy/piper
- Qwen3: https://github.com/QwenLM/Qwen3
- Mistral 3 announcement: https://mistral.ai/news/mistral-3/
- ComfyUI: https://github.com/Comfy-Org/ComfyUI
- ComfyUI server routes: https://github.com/Comfy-Org/docs/blob/main/development/comfyui-server/comms_routes.mdx
