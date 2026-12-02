"""Longer CPU experiment with two training sources and one untouched test source.

Each fold holds out one approved source for final evaluation. The other two
sources are each split deterministically into 90% training bytes and 10%
validation bytes. Validation is used only for checkpoint selection; statistical
baselines are fitted on training bytes only. Manifest hashes and permissions
are rechecked before any source is admitted.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRAIN = ROOT / "research" / "train_northstar_mind.py"
COMPARE = ROOT / "research" / "compare_mind_baselines.py"
DEFAULT_MANIFEST = ROOT / "research" / "dataset" / "corpus_manifest.csv"
DEFAULT_SOURCE_DIR = ROOT / "research" / "dataset" / "candidates"


def approved_sources(manifest: Path, source_dir: Path) -> dict[str, bytes]:
    with manifest.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    required = {"source_id", "content_hash_sha256", "rights_status", "ml_training_permission"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError(f"Manifest must contain {sorted(required)}")
    sources: dict[str, bytes] = {}
    for row in rows:
        if row.get("rights_status", "").strip().lower() != "approved":
            continue
        if row.get("ml_training_permission", "").strip().lower() != "yes":
            continue
        source_id = row["source_id"].strip()
        expected = row["content_hash_sha256"].strip().lower()
        if source_id in sources:
            raise ValueError(f"Duplicate approved source ID: {source_id}")
        if len(expected) != 64:
            raise ValueError(f"Invalid SHA-256 for {source_id}")
        path = source_dir / f"{source_id}.txt"
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"SHA-256 mismatch for approved source {source_id}")
        if len(raw) < 256:
            raise ValueError(f"Approved source {source_id} is too short")
        sources[source_id] = raw
    if len(sources) < 3:
        raise ValueError("At least three approved sources are required")
    return dict(sorted(sources.items()))


def write_fold(sources: dict[str, bytes], evaluation_id: str, folder: Path) -> tuple[Path, Path, Path, list[str]]:
    train_parts: list[bytes] = []
    validation_parts: list[bytes] = []
    train_ids = [sid for sid in sources if sid != evaluation_id]
    if len(train_ids) < 2:
        raise ValueError("Each fold requires at least two training sources")
    for sid in train_ids:
        raw = sources[sid].strip()
        cut = int(len(raw) * 0.9)
        if cut <= 129 or len(raw) - cut <= 129:
            raise ValueError(f"Source {sid} is too short for a safe 90/10 split")
        train_parts.append(b"[SOURCE " + sid.encode() + b"]\n" + raw[:cut])
        validation_parts.append(b"[SOURCE " + sid.encode() + b"]\n" + raw[cut:])
    train_path = folder / "train.txt"
    validation_path = folder / "validation.txt"
    evaluation_path = folder / "evaluation.txt"
    train_path.write_bytes(b"\n\n".join(train_parts) + b"\n")
    validation_path.write_bytes(b"\n\n".join(validation_parts) + b"\n")
    evaluation_path.write_bytes(b"[SOURCE " + evaluation_id.encode() + b"]\n" + sources[evaluation_id].strip() + b"\n")
    return train_path, validation_path, evaluation_path, train_ids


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
    groups: dict[tuple[float, int], list[dict[str, object]]] = {}
    for row in rows:
        key = (float(row["learning_rate"]), int(row["block_size"]))
        groups.setdefault(key, []).append(row)
    summaries = []
    for (learning_rate, block_size), items in sorted(groups.items()):
        gaps = [float(item["trained_minus_best_baseline_nats_per_byte"]) for item in items]
        summaries.append({
            "learning_rate": learning_rate,
            "block_size": block_size,
            "runs": len(items),
            "mean_neural_nats_per_byte": statistics.fmean(float(x["trained_northstar_nats_per_byte"]) for x in items),
            "mean_validation_loss": statistics.fmean(float(x["best_validation_loss"]) for x in items),
            "mean_bigram_nats_per_byte": statistics.fmean(float(x["training_bigram_nats_per_byte"]) for x in items),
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
    parser.add_argument("--learning-rates", type=float, nargs="+", default=[0.001, 0.002])
    parser.add_argument("--steps", type=int, default=600)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--block-sizes", type=int, nargs="+", default=[128])
    args = parser.parse_args()

    if not args.seeds or len(args.seeds) != len(set(args.seeds)):
        parser.error("seeds must be non-empty and unique")
    if not args.learning_rates or any(rate <= 0 for rate in args.learning_rates):
        parser.error("learning rates must be positive")
    if len(args.learning_rates) != len(set(args.learning_rates)):
        parser.error("learning rates must be unique")
    if args.steps < 1 or args.batch_size < 1 or not args.block_sizes or any(size < 8 for size in args.block_sizes):
        parser.error("steps/batch-size must be positive and every block-size at least 8")
    if len(args.block_sizes) != len(set(args.block_sizes)):
        parser.error("block-sizes must be unique")

    sources = approved_sources(args.manifest, args.source_dir)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []

    with tempfile.TemporaryDirectory(prefix="northstar-mind-recipe-") as tmp:
        temp_root = Path(tmp)
        for fold, evaluation_id in enumerate(sources):
            for learning_rate in args.learning_rates:
                for block_size in args.block_sizes:
                    for seed in args.seeds:
                        tag = f"fold-{fold + 1}-lr-{learning_rate:g}-block-{block_size}-seed-{seed}"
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
                            "--batch-size", str(args.batch_size), "--block-size", str(block_size),
                            "--learning-rate", str(learning_rate), "--seed", str(seed),
                            "--eval-interval", "100",
                        ])
                        metadata_path = checkpoint.with_suffix(checkpoint.suffix + ".metadata.json")
                        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                        metrics = parse_metrics(run([
                            sys.executable, str(COMPARE), str(checkpoint),
                            str(train_path), str(evaluation_path), "--seed", str(seed),
                        ]))
                        rows.append({
                            "fold": fold + 1,
                            "training_source_ids": ";".join(train_ids),
                            "validation_source_ids": ";".join(train_ids) + " (held-out 10% tails)",
                            "evaluation_source_id": evaluation_id,
                            "learning_rate": learning_rate,
                            "seed": seed,
                            "steps": args.steps,
                            "batch_size": args.batch_size,
                            "block_size": block_size,
                            "training_bytes": train_path.stat().st_size,
                            "validation_bytes": validation_path.stat().st_size,
                            "evaluation_bytes": evaluation_path.stat().st_size,
                            "best_validation_step": metadata["best_validation_step"],
                            "best_validation_loss": metadata["best_full_validation_loss"],
                            **metrics,
                        })

    summaries = aggregate(rows)
    result = {
        "model": "Northstar Mind v0.1",
        "experiment": "two-source training, held-out-source evaluation, longer CPU recipe sweep",
        "device": "CPU only",
        "approved_source_ids": list(sources),
        "data_policy": "Only manifest-approved, hash-verified source documents; no new data admitted.",
        "split_policy": "Two approved sources provide 90% training bytes and 10% validation bytes each; the third source is untouched for final evaluation.",
        "runs": len(rows),
        "configuration": {
            "seeds": args.seeds, "learning_rates": args.learning_rates,
            "steps": args.steps, "batch_size": args.batch_size, "block_sizes": args.block_sizes,
        },
        "per_run": rows,
        "by_learning_rate": summaries,
        "limitations": [
            "Only three short approved internal documents are available.",
            "Validation segments are from the two training documents; final evaluation remains source-disjoint.",
            "This is a small-corpus diagnostic, not evidence of general language ability.",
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
            "learning_rate={learning_rate:g} block_size={block_size} runs={runs} mean_neural={mean_neural_nats_per_byte:.6f} "
            "mean_bigram={mean_bigram_nats_per_byte:.6f} mean_gap={mean_gap_to_best_baseline:.6f} "
            "wins={neural_wins}".format(**item)
        )


if __name__ == "__main__":
    main()
