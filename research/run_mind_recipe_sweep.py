"""Controlled CPU recipe sweep for Northstar Mind.

Uses only the already-approved, hash-verified corpus. Each run uses a
source-disjoint train/validation/evaluation fold and compares the trained
checkpoint with count-based baselines on the exact same held-out bytes.
No network access, model downloads, GPU, or paid service is used.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREPARE = ROOT / "research" / "prepare_mind_dataset.py"
TRAIN = ROOT / "research" / "train_northstar_mind.py"
COMPARE = ROOT / "research" / "compare_mind_baselines.py"
DEFAULT_MANIFEST = ROOT / "research" / "dataset" / "corpus_manifest.csv"
DEFAULT_SOURCE_DIR = ROOT / "research" / "dataset" / "candidates"


def approved_ids(manifest: Path) -> list[str]:
    with manifest.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    required = {"source_id", "rights_status", "ml_training_permission"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError(f"Manifest must contain {sorted(required)}")
    ids = [
        row["source_id"].strip()
        for row in rows
        if row.get("rights_status", "").strip().lower() == "approved"
        and row.get("ml_training_permission", "").strip().lower() == "yes"
    ]
    if len(ids) < 3:
        raise ValueError("At least three approved ML-permitted sources are required")
    if len(ids) != len(set(ids)):
        raise ValueError("Approved source IDs must be unique")
    return sorted(ids)


def parse_metrics(output: str) -> dict[str, float]:
    result: dict[str, float] = {}
    for line in output.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        try:
            result[key.strip()] = float(value.strip())
        except ValueError:
            continue
    required = {
        "trained_northstar_nats_per_byte",
        "training_unigram_nats_per_byte",
        "training_bigram_nats_per_byte",
        "best_baseline_nats_per_byte",
        "trained_minus_best_baseline_nats_per_byte",
    }
    missing = required - result.keys()
    if missing:
        raise RuntimeError(f"Baseline comparison missing: {sorted(missing)}")
    return result


def aggregate(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    groups: dict[float, list[dict[str, object]]] = {}
    for row in rows:
        groups.setdefault(float(row["learning_rate"]), []).append(row)
    summaries = []
    for learning_rate, items in sorted(groups.items()):
        gaps = [float(item["trained_minus_best_baseline_nats_per_byte"]) for item in items]
        summaries.append({
            "learning_rate": learning_rate,
            "runs": len(items),
            "mean_neural_nats_per_byte": statistics.fmean(
                float(item["trained_northstar_nats_per_byte"]) for item in items
            ),
            "mean_unigram_nats_per_byte": statistics.fmean(
                float(item["training_unigram_nats_per_byte"]) for item in items
            ),
            "mean_bigram_nats_per_byte": statistics.fmean(
                float(item["training_bigram_nats_per_byte"]) for item in items
            ),
            "mean_gap_to_best_baseline": statistics.fmean(gaps),
            "neural_wins": sum(gap < 0 for gap in gaps),
        })
    return summaries


def run(command: list[str]) -> str:
    result = subprocess.run(command, cwd=ROOT, check=True, capture_output=True, text=True)
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, file=sys.stderr, end="")
    return result.stdout


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "research" / "benchmark-results" / "recipe-sweep")
    parser.add_argument("--seeds", type=int, nargs="+", default=[42, 43])
    parser.add_argument("--learning-rates", type=float, nargs="+", default=[1e-4, 3e-4, 1e-3])
    parser.add_argument("--steps", type=int, default=150)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--block-size", type=int, default=128)
    args = parser.parse_args()

    if not args.seeds or len(args.seeds) != len(set(args.seeds)):
        parser.error("seeds must be non-empty and unique")
    if not args.learning_rates or any(rate <= 0 for rate in args.learning_rates):
        parser.error("learning rates must be positive")
    if len(args.learning_rates) != len(set(args.learning_rates)):
        parser.error("learning rates must be unique")
    if args.steps < 1 or args.batch_size < 1 or args.block_size < 8:
        parser.error("steps/batch-size must be positive and block-size at least 8")

    ids = approved_ids(args.manifest)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []

    with tempfile.TemporaryDirectory(prefix="northstar-mind-recipe-") as tmp:
        temp_root = Path(tmp)
        for fold, evaluation_id in enumerate(ids):
            validation_id = ids[(fold + 1) % len(ids)]
            for learning_rate in args.learning_rates:
                for seed in args.seeds:
                    tag = f"fold-{fold + 1}-lr-{learning_rate:g}-seed-{seed}"
                    work = temp_root / tag
                    prepared = work / "prepared"
                    checkpoint = work / "northstar_mind.pt"
                    run([
                        sys.executable, str(PREPARE), str(args.manifest), str(args.source_dir),
                        "--output-dir", str(prepared), "--seed", str(seed),
                        "--validation-source-id", validation_id,
                        "--evaluation-source-id", evaluation_id,
                    ])
                    run([
                        sys.executable, str(TRAIN), str(prepared / "train.txt"),
                        "--validation-corpus", str(prepared / "validation.txt"),
                        "--output", str(checkpoint), "--steps", str(args.steps),
                        "--batch-size", str(args.batch_size), "--block-size", str(args.block_size),
                        "--learning-rate", str(learning_rate), "--seed", str(seed),
                    ])
                    metrics = parse_metrics(run([
                        sys.executable, str(COMPARE), str(checkpoint),
                        str(prepared / "train.txt"), str(prepared / "evaluation.txt"),
                        "--seed", str(seed),
                    ]))
                    rows.append({
                        "fold": fold + 1,
                        "training_source_id": next(
                            sid for sid in ids if sid not in {validation_id, evaluation_id}
                        ) if len(ids) == 3 else ";".join(
                            sid for sid in ids if sid not in {validation_id, evaluation_id}
                        ),
                        "validation_source_id": validation_id,
                        "evaluation_source_id": evaluation_id,
                        "learning_rate": learning_rate,
                        "seed": seed,
                        "steps": args.steps,
                        "batch_size": args.batch_size,
                        "block_size": args.block_size,
                        **metrics,
                    })

    summaries = aggregate(rows)
    result = {
        "model": "Northstar Mind v0.1",
        "experiment": "CPU learning-rate sweep",
        "device": "CPU only",
        "approved_source_ids": ids,
        "data_policy": "Only manifest-approved, hash-verified source documents; no new data admitted.",
        "runs": len(rows),
        "configuration": {
            "seeds": args.seeds,
            "learning_rates": args.learning_rates,
            "steps": args.steps,
            "batch_size": args.batch_size,
            "block_size": args.block_size,
        },
        "per_run": rows,
        "by_learning_rate": summaries,
        "limitations": [
            "Only three short approved internal documents are available.",
            "Each fold trains on one source document with the current three-source corpus.",
            "This is a hyperparameter diagnostic, not evidence of general language ability.",
            "Byte-level loss does not measure generation quality or media-production usefulness.",
        ],
    }
    json_path = args.output_dir / "mind_recipe_sweep.json"
    csv_path = args.output_dir / "mind_recipe_sweep.csv"
    json_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"recipe_sweep_runs={len(rows)}")
    print(f"summary_json={json_path}")
    print(f"per_run_csv={csv_path}")
    for item in summaries:
        print(
            "learning_rate={learning_rate:g} runs={runs} mean_neural={mean_neural_nats_per_byte:.6f} "
            "mean_bigram={mean_bigram_nats_per_byte:.6f} mean_gap={mean_gap_to_best_baseline:.6f} "
            "wins={neural_wins}".format(**item)
        )


if __name__ == "__main__":
    main()
