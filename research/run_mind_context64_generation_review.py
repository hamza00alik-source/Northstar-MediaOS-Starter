"""Train the leading context-64 candidate and create a paired human-review set."""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRAIN = ROOT / "research" / "train_northstar_mind.py"
GENERATE = ROOT / "research" / "run_mind_generation_benchmark.py"

try:
    from .run_mind_recipe_sweep import approved_sources, write_fold
except ImportError:
    from run_mind_recipe_sweep import approved_sources, write_fold


def run(command: list[str]) -> None:
    result = subprocess.run(command, cwd=ROOT, check=True, capture_output=True, text=True)
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, file=sys.stderr, end="")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, nargs="+", default=[42, 43, 44, 45, 46])
    parser.add_argument("--steps", type=int, default=600)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--learning-rate", type=float, default=0.002)
    parser.add_argument("--block-size", type=int, default=64)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "research" / "benchmark-results" / "context64-generation")
    args = parser.parse_args()
    if not args.seeds or len(args.seeds) != len(set(args.seeds)):
        parser.error("seeds must be non-empty and unique")
    if args.steps < 1 or args.batch_size < 1 or args.block_size < 8 or args.learning_rate <= 0:
        parser.error("steps, batch-size, block-size and learning-rate must be positive")

    manifest = ROOT / "research" / "dataset" / "corpus_manifest.csv"
    source_dir = ROOT / "research" / "dataset" / "candidates"
    sources = approved_sources(manifest, source_dir)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    all_records: list[dict[str, object]] = []
    all_reviews: list[dict[str, str]] = []

    with tempfile.TemporaryDirectory(prefix="northstar-context64-review-") as tmp:
        temp_root = Path(tmp)
        for fold, evaluation_id in enumerate(sources):
            for seed in args.seeds:
                tag = f"fold-{fold + 1}-seed-{seed}"
                work = temp_root / tag
                work.mkdir(parents=True)
                train_path, validation_path, evaluation_path, train_ids = write_fold(
                    sources, evaluation_id, work
                )
                checkpoint = work / "northstar_mind.pt"
                run([
                    sys.executable, str(TRAIN), str(train_path),
                    "--validation-corpus", str(validation_path),
                    "--output", str(checkpoint), "--steps", str(args.steps),
                    "--batch-size", str(args.batch_size),
                    "--block-size", str(args.block_size),
                    "--learning-rate", str(args.learning_rate),
                    "--seed", str(seed), "--eval-interval", "100",
                ])
                generation_dir = work / "generation"
                run([
                    sys.executable, str(GENERATE), str(checkpoint), str(train_path),
                    "--output-dir", str(generation_dir), "--seed", str(seed),
                ])
                samples = generation_dir / "mind_generation_samples.jsonl"
                for line in samples.read_text(encoding="utf-8").splitlines():
                    record = json.loads(line)
                    record.update({
                        "fold": fold + 1,
                        "training_source_ids": train_ids,
                        "validation_source_ids": train_ids,
                        "evaluation_source_id": evaluation_id,
                        "context_length": args.block_size,
                        "training_steps": args.steps,
                    })
                    all_records.append(record)
                review = generation_dir / "mind_generation_review.csv"
                with review.open(newline="", encoding="utf-8") as handle:
                    for row in csv.DictReader(handle):
                        row.update({
                            "fold": str(fold + 1),
                            "training_source_ids": ";".join(train_ids),
                            "validation_source_ids": ";".join(train_ids),
                            "evaluation_source_id": evaluation_id,
                            "context_length": str(args.block_size),
                            "training_steps": str(args.steps),
                        })
                        all_reviews.append(row)

    jsonl_path = args.output_dir / "context64_generation_samples.jsonl"
    with jsonl_path.open("w", encoding="utf-8") as handle:
        for record in all_records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\\n")

    csv_path = args.output_dir / "context64_human_review.csv"
    fields = list(all_reviews[0])
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(all_reviews)

    summary = {
        "experiment": "context-64 paired generation human review",
        "device": "CPU only",
        "runs": len(sources) * len(args.seeds),
        "generation_pairs": len(all_records),
        "approved_source_ids": list(sources),
        "training_data_policy": "Only the three approved, hash-verified Northstar documents.",
        "configuration": {
            "seeds": args.seeds, "steps": args.steps,
            "batch_size": args.batch_size, "learning_rate": args.learning_rate,
            "block_size": args.block_size,
        },
        "review_status": "Human ratings intentionally blank; no quality result claimed.",
        "limitations": [
            "Three short internal documents are not a representative language corpus.",
            "Generation diagnostics are not editorial quality scores.",
            "All outputs require human review before any production use.",
        ],
        "samples_jsonl": jsonl_path.name,
        "human_review_csv": csv_path.name,
    }
    summary_path = args.output_dir / "context64_generation_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\\n", encoding="utf-8")
    print(f"context64_training_runs={summary['runs']}")
    print(f"paired_generation_samples={summary['generation_pairs']}")
    print(f"human_review_csv={csv_path}")


if __name__ == "__main__":
    main()
