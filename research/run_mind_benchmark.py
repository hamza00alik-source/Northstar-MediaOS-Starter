"""Run source-rotating, multi-seed CPU benchmarks for Northstar Mind.

Every fold holds out one approved document for evaluation and a different
approved document for validation. Remaining approved documents form training.
With the current three-document corpus this deliberately means one training
document per fold. No data is downloaded and no rights status is inferred.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREPARE = ROOT / "research" / "prepare_mind_dataset.py"
TRAIN = ROOT / "research" / "train_northstar_mind.py"
COMPARE = ROOT / "research" / "compare_mind_baselines.py"
GENERATE = ROOT / "research" / "run_mind_generation_benchmark.py"


def approved_ids(manifest: Path) -> list[str]:
    with manifest.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    ids = [
        row["source_id"].strip()
        for row in rows
        if row.get("rights_status", "").strip().lower() == "approved"
        and row.get("ml_training_permission", "").strip().lower() == "yes"
    ]
    if len(ids) < 3:
        raise ValueError("At least three approved, ML-permitted sources are required")
    if len(ids) != len(set(ids)):
        raise ValueError("Approved source IDs must be unique")
    return sorted(ids)


def run(command: list[str]) -> str:
    result = subprocess.run(
        command, cwd=ROOT, check=True, capture_output=True, text=True
    )
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, file=sys.stderr, end="")
    return result.stdout


def parse_metrics(output: str) -> dict[str, float]:
    metrics: dict[str, float] = {}
    for line in output.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        try:
            metrics[key.strip()] = float(value.strip())
        except ValueError:
            continue
    required = {
        "trained_northstar_nats_per_byte",
        "untrained_same_architecture_nats_per_byte",
        "training_unigram_nats_per_byte",
        "training_bigram_nats_per_byte",
        "uniform_256_byte_nats_per_byte",
        "best_baseline_nats_per_byte",
        "trained_minus_best_baseline_nats_per_byte",
    }
    missing = required - metrics.keys()
    if missing:
        raise RuntimeError(f"Baseline comparison output missing metrics: {sorted(missing)}")
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=ROOT / "research/dataset/corpus_manifest.csv")
    parser.add_argument("--source-dir", type=Path, default=ROOT / "research/dataset/candidates")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "research/benchmark-results")
    parser.add_argument("--seeds", default="42,43,44")
    parser.add_argument("--steps", type=int, default=300)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--block-size", type=int, default=128)
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    args = parser.parse_args()

    seeds = [int(item.strip()) for item in args.seeds.split(",") if item.strip()]
    if not seeds or len(seeds) != len(set(seeds)):
        parser.error("--seeds must contain one or more unique comma-separated integers")
    if args.steps < 1:
        parser.error("--steps must be positive")

    ids = approved_ids(args.manifest)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    generation_records: list[dict[str, object]] = []

    with tempfile.TemporaryDirectory(prefix="northstar-mind-benchmark-") as tmp:
        tmp_root = Path(tmp)
        for fold_index, evaluation_id in enumerate(ids):
            validation_id = ids[(fold_index + 1) % len(ids)]
            for seed in seeds:
                tag = f"fold-{fold_index + 1}-{evaluation_id}-seed-{seed}"
                prepared = tmp_root / tag / "prepared"
                checkpoint = tmp_root / tag / "mind.pt"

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
                    "--learning-rate", str(args.learning_rate), "--seed", str(seed),
                ])
                comparison = run([
                    sys.executable, str(COMPARE), str(checkpoint),
                    str(prepared / "train.txt"), str(prepared / "evaluation.txt"),
                    "--seed", str(seed),
                ])
                metrics = parse_metrics(comparison)

                generation_dir = tmp_root / tag / "generation"
                run([
                    sys.executable, str(GENERATE), str(checkpoint), str(prepared / "train.txt"),
                    "--output-dir", str(generation_dir), "--seed", str(seed),
                ])
                generation_file = generation_dir / "mind_generation_samples.jsonl"
                for line in generation_file.read_text(encoding="utf-8").splitlines():
                    record = json.loads(line)
                    record.update({
                        "fold": fold_index + 1,
                        "training_source_ids": ",".join(
                            sid for sid in ids if sid not in {validation_id, evaluation_id}
                        ),
                        "validation_source_id": validation_id,
                        "evaluation_source_id": evaluation_id,
                    })
                    generation_records.append(record)

                rows.append({
                    "fold": fold_index + 1,
                    "training_source_ids": ",".join(
                        sid for sid in ids if sid not in {validation_id, evaluation_id}
                    ),
                    "validation_source_id": validation_id,
                    "evaluation_source_id": evaluation_id,
                    "seed": seed,
                    "steps": args.steps,
                    **metrics,
                    "neural_beats_best_baseline": metrics["trained_minus_best_baseline_nats_per_byte"] < 0,
                })

    csv_path = args.output_dir / "mind_benchmark_results.csv"
    json_path = args.output_dir / "mind_benchmark_results.json"
    fieldnames = list(rows[0])
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "model": "Northstar Mind v0.1",
        "evaluation_method": "source-rotating held-out document; independent validation document; remaining approved sources train",
        "approved_source_ids": ids,
        "seeds": seeds,
        "steps_per_run": args.steps,
        "runs": len(rows),
        "neural_wins": sum(bool(row["neural_beats_best_baseline"]) for row in rows),
        "results": rows,
        "limitations": [
            "With three approved documents, each fold trains on only one document.",
            "The benchmark is exploratory and cannot establish general language ability.",
            "Byte-level cross-entropy does not measure story quality, factuality, safety, or usefulness.",
            "The three documents are original internal project drafts, not a broad representative corpus.",
        ],
    }
    json_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    generation_jsonl = args.output_dir / "mind_generation_samples.jsonl"
    with generation_jsonl.open("w", encoding="utf-8") as handle:
        for record in generation_records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    review_fields = [
        "fold", "prompt_id", "category", "seed", "evaluation_source_id",
        "neural_output", "bigram_baseline_output",
        "neural_coherence_1to5", "neural_brief_adherence_1to5",
        "neural_factual_grounding_1to5", "neural_repetition_1to5",
        "neural_editorial_usefulness_1to5",
        "baseline_coherence_1to5", "baseline_brief_adherence_1to5",
        "baseline_factual_grounding_1to5", "baseline_repetition_1to5",
        "baseline_editorial_usefulness_1to5", "reviewer_notes",
    ]
    review_csv = args.output_dir / "mind_generation_review.csv"
    with review_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=review_fields)
        writer.writeheader()
        for record in generation_records:
            writer.writerow({key: record.get(key, "") for key in review_fields})

    print(f"generation_samples={len(generation_records)}")
    print(f"generation_jsonl={generation_jsonl}")
    print(f"generation_review_csv={review_csv}")
    print(f"benchmark_runs={len(rows)}")
    print(f"neural_wins={summary['neural_wins']}")
    print(f"csv={csv_path}")
    print(f"json={json_path}")


if __name__ == "__main__":
    main()
