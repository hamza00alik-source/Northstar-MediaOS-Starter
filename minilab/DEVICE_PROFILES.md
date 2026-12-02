# MiniLab device profiles and acceptance gates

Northstar MiniLab targets local execution, not a universal speed guarantee.

| Tier | Intended device | Design target |
|---|---|---|
| Micro | Entry-level Android / very low RAM | Small models, streaming inputs, minimal dependencies |
| Mobile | Mid-range Android | Quantized compact models and bounded memory |
| Desktop CPU | Ordinary laptop/desktop | Larger CPU variants and local batch training |
| Extended | More capable local hardware | Optional larger variants; never required |

## Required measurements per release
- Model file size
- Peak resident memory
- Cold-start time
- Single-item inference latency
- Throughput under sustained load
- CPU architecture and runtime version
- Accuracy on a held-out, rights-cleared test set
- Offline operation with network disabled

A model is not labelled device-compatible until it has been measured on that device class. "Runs on any device" means the lab aims to offer an appropriate small variant, not that every model fits every device.
