# Northstar free GPU experiment path

**Research snapshot:** 2026-12-01  
**Status:** Notebook prepared; no GPU session launched and no model weights downloaded by Northstar.

## Recommended first experiment

Use the manual Kaggle notebook:

[`notebooks/kaggle_cogvideox2b_pink_salt_test.ipynb`](../notebooks/kaggle_cogvideox2b_pink_salt_test.ipynb)

It runs one 6.125-second CogVideoX-2B sample, records runtime/GPU/seed/output SHA-256, and writes an MP4 plus JSON metadata. It has no API key, paid endpoint, or automatic execution. It only runs when the user manually starts the notebook.

### Why CogVideoX-2B

The model card lists Apache-2.0 weights. Current Hugging Face Diffusers docs report about 12.5GB VRAM for optimized FP16 inference and 7.8GB for INT8 on the documented test setup. The optimization measurements have not been validated across all GPU architectures. Sequential CPU offload can reduce memory below 4GB, but is very slow. T4 inference is experimental, not guaranteed: T4 is Turing, while the model card says its optimized memory figures were measured on A100/H100 and its general adaptation guidance targets Ampere and newer. The card mentions a separate quantized T4 route, which this first notebook does not configure. It produces approximately six seconds at 8fps and 720×480, with English prompts. This is a first technical smoke test, not a final quality recommendation.

Official card: https://huggingface.co/zai-org/CogVideoX-2b

## Candidate free compute routes

| Route | What is currently documented | Northstar assessment |
|---|---|---|
| Kaggle Notebooks | Kaggle announced P100 retirement on 15 September 2026 and T4x2 as a notebook accelerator option, with two T4 GPUs of 16GB each. Availability and free-account quota must be confirmed in the actual notebook UI. This notebook uses GPU 0 only; it does not combine the two cards' VRAM. | **First route to try.** Check accelerator options before running; do not choose any paid hardware. |
| Google Colab Free | GPU access is free but restricted, dynamic and not guaranteed. Hardware type, quotas and maximum runtime vary. Free runtimes can last up to 12 hours depending on availability and usage. | Backup route; not a dependable production worker. |
| Hugging Face ZeroGPU Spaces | Existing Spaces are free to use; free accounts receive a published daily GPU quota of 5 minutes. Shared RTX Pro 6000 Blackwell hardware is allocated dynamically. | Useful for short demonstrations and smoke tests, but five minutes/day is not a production video pipeline. |
| Local ComfyUI | Software is open source; inference still requires a suitable GPU-equipped computer. | Not available on the current Android-only local setup unless another computer is provided. |

Official sources:
- Kaggle P100 retirement and T4x2 announcement: https://www.kaggle.com/discussions/product-announcements/735239
- Kaggle notebook documentation: https://www.kaggle.com/docs/notebooks
- Google Colab FAQ: https://research.google.com/colaboratory/faq.html
- Hugging Face ZeroGPU documentation: https://huggingface.co/docs/hub/main/spaces-zerogpu

## Execution safety

- This notebook is a user-triggered experiment. It does not run automatically from MediaOS.
- Do not store Hugging Face or Kaggle credentials in the notebook.
- Do not use paid GPU upgrades, cloud VMs, API credits or billing-enabled services.
- If no free accelerator is available, stop and wait. Do not silently switch to paid compute.
- Keep generated files private until product accuracy, rights and commercial-use conditions have been reviewed.
- A successful one-shot generation does not prove 20–30 second multi-shot continuity, reliable daily throughput, or commercial readiness.

## Next evidence required

1. In Kaggle Settings → Session options, select the free T4x2 accelerator if it is offered, and enable Internet for public package/model downloads. Do not enter payment details or credentials.
2. Notebook completes one sample without OOM or paid resources.
3. MP4 and JSON metadata are saved.
4. Human review scores the same benchmark rubric used by MediaOS.
5. Only after that do we build a reusable Kaggle/remote-worker adapter; no unattended notebook execution.
