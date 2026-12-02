"""Inspect a notebook training environment without downloading or training anything."""
import json
import platform
import sys


def main():
    report = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "torch_available": False,
        "cuda_available": False,
        "gpu_count": 0,
        "gpus": [],
        "note": "Environment inspection only; no model downloads or training started.",
    }
    try:
        import torch

        report["torch_available"] = True
        report["torch_version"] = torch.__version__
        report["cuda_available"] = torch.cuda.is_available()
        report["cuda_version"] = torch.version.cuda
        if report["cuda_available"]:
            report["gpu_count"] = torch.cuda.device_count()
            report["gpus"] = [
                {
                    "index": index,
                    "name": torch.cuda.get_device_name(index),
                    "memory_total_bytes": torch.cuda.get_device_properties(index).total_memory,
                }
                for index in range(torch.cuda.device_count())
            ]
    except ImportError:
        report["torch_note"] = "PyTorch is not installed in this environment."

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
