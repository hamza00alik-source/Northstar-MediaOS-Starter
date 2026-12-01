"""Run source-disjoint leave-one-document-out CPU benchmarks across seeds.

For each fold, one approved document is held out for evaluation, one distinct
document is used for validation, and the remaining document(s) are used to train.
All inputs are hash-verified against the approved manifest. No network access.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import math
import re
import subprocess
import sys
from pathlib import Path


def load_approved(manifest: Path, source_dir: Path) -> list[tuple[str, bytes]]:
    with manifest.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    required = {"source_id", "content_hash_sha256", "ml_training_permission", "rights_status"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError(f"Manifest missing required columns: {sorted(required)}")
    docs = []
    seen = set()
    for row in rows:
        if row.get("rights_status", "").strip().lower() != "approved":
            continue
        if row.get("ml_training_permission", "").strip().lower() != "yes":
            continue
        source_id = row["source_id"].strip()
        expected = row["content_hash_sha256"].strip().lower()
        if not source_id or source_id in seen or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", source_id):
            raise ValueError(f"Invalid or duplicate approved source_id: {source_id!r}")
        if not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError(f"Invalid SHA-256 for {source_id}")
        raw = (source_dir / f"{source_id}.txt").read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"SHA-256 mismatch for {source_id}")
        if len(raw.strip()) < 256:
            raise ValueError(f"Source {source_id} is too short")
        raw.decode("utf-8")
        docs.append((source_id, raw.strip()))
        seen.add(source_id)
    if len(docs) < 3:
        raise ValueError("Need at least three approved, hash-verified documents")
    return sorted(docs, key=lambda item: item[0])


def write_folds(docs: list[tuple[str, bytes]], output_dir: Path) -> list[dict[str, str]]:
    """Write deterministic folds with distinct train, validation and eval sources."""
    if len(docs) < 3:
        raise ValueError("At least three documents are required")
    output_dir.mkdir(parents=True, exist_ok=True)
    folds = []
    for eval_index, (eval_id, eval_bytes) in enumerate(docs):
        remaining = [doc for i, doc in enumerate(docs) if i != eval_index]
        val_id, val_bytes = remaining[-1]
        train_docs = remaining[:-1]
        train_path = output_dir / f"fold_{eval_index + 1}_train.txt"
        val_path = output_dir / f"fold_{eval_index + 1}_validation.txt"
        eval_path = output_dir / f"fold_{eval_index + 1}_evaluation.txt"
        train_path.write_bytes(b"\n\n".join(body for _, body in train_docs) + b"\n")
        val_path.write_bytes(val_bytes + b"\n")
        eval_path.write_bytes(eval_bytes + b"\n")
        folds.append({
            "fold": str(eval_index + 1),
            "train_sources": ";".join(source_id for source_id, _ in train_docs),
            "validation_source": val_id,
            "evaluation_source": eval_id,
            "train_path": str(train_path),
            "validation_path": str(val_path),
            "evaluation_path": str(eval_path),
        })
    return folds


def run(command: list[str]) -> str:
    print("$ " + " ".join(command), flush=True)
    result = subprocess.run(command, check=True, text=True, capture_output=True)
    if result.stdout:
        print(result.stdout, end="", flush=True)
    if result.stderr:
        print(result.stderr, file=sys.stderr, end="", flush=True)
    return result.stdout


def parse_metric(output: str, name: str) -> float:
    match = re.search(rf"^{re.escape(name)}=([0-9.eE+-]+)$", output, re.MULTILINE)
    if not match:
        raise ValueError(f"Metric {name!r} missing from baseline comparison output")
    value = float(match.group(1))
    if not math.isfinite(value):
        raise ValueError(f"Metric {name!r} is not finite")
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path("research/dataset/corpus_manifest.csv"))
    parser.add_argument("--source-dir", type=Path, default=Path("research/dataset/candidates"))
    parser.add_argument("--output-dir", type=Path, default=Path("research/benchmark_runs/cross_validation"))
    parser.add_argument("--seeds", type=int, nargs="+", default=[42, 43, 44])
    parser.add_argument("--steps", type=int, default=100)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--block-size", type=int, default=128)
    args = parser.parse_args()
    if not args.seeds or args.steps < 1 or args.batch_size < 1 or args.block_size < 8:
        parser.error("Provide seeds and positive steps/batch-size; block-size must be >= 8")

    docs = load_approved(args.manifest, args.source_dir)
    folds = write_folds(docs, args.output_dir / "splits")
    print(f"approved_documents={len(docs)}")
    print(f"folds={len(folds)} seeds={len(args.seeds)} runs={len(folds) * len(args.seeds)}")

    rows = []
    for fold in folds:
        for seed in args.seeds:
            tag = f"fold_{fold['fold']}_seed_{seed}"
            checkpoint = args.output_dir / f"{tag}.pt"
            train_cmd = [
                sys.executable, "research/train_northstar_mind.py", fold["train_path"],
                "--validation-corpus", fold["validation_path"],
                "--output", str(checkpoint), "--steps", str(args.steps),
                "--batch-size", str(args.batch_size), "--block-size", str(args.block_size),
                "--learning-rate", "0.0003", "--seed", str(seed),
            ]
            run(train_cmd)
            compare_output = run([
                sys.executable, "research/compare_mind_baselines.py", str(checkpoint),
                fold["train_path"], fold["evaluation_path"], "--seed", str(seed),
            ])
            row = {
                "fold": fold["fold"], "seed": str(seed),
                "train_sources": fold["train_sources"],
                "validation_source": fold["validation_source"],
                "evaluation_source": fold["evaluation_source"],
                "trained_nats_per_byte": parse_metric(compare_output, "trained_northstar_nats_per_byte"),
                "untrained_nats_per_byte": parse_metric(compare_output, "untrained_same_architecture_nats_per_byte"),
                "unigram_nats_per_byte": parse_metric(compare_output, "training_unigram_nats_per_byte"),
                "bigram_nats_per_byte": parse_metric(compare_output, "training_bigram_nats_per_byte"),
                "uniform_nats_per_byte": parse_metric(compare_output, "uniform_256_byte_nats_per_byte"),
                "trained_minus_best_baseline": parse_metric(compare_output, "trained_minus_best_baseline_nats_per_byte"),
            }
            rows.append(row)
            print(f"RESULT {tag}: trained={row['trained_nats_per_byte']:.6f} "
                  f"bigram={row['bigram_nats_per_byte']:.6f} "
                  f"delta={row['trained_minus_best_baseline']:.6f}", flush=True)

    results_path = args.output_dir / "results.csv"
    results_path.parent.mkdir(parents=True, exist_ok=True)
    with results_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    summary_path = args.output_dir / "summary.txt"
    deltas = [row["trained_minus_best_baseline"] for row in rows]
    mean_delta = sum(deltas) / len(deltas)
    summary_path.write_text(
        f"documents={len(docs)}\\nfolds={len(folds)}\\nseeds={len(args.seeds)}\\n"
        f"runs={len(rows)}\\nmean_trained_minus_best_baseline_nats_per_byte={mean_delta:.6f}\\n"
        f"wins_vs_best_baseline={sum(delta < 0 for delta in deltas)}\\n"
        "Interpretation: negative delta means the trained neural model beat all listed baselines. "
        "This small corpus is exploratory, not evidence of general capability.\\n",
        encoding="utf-8",
    )
    print(summary_path.read_text(), end="")
    print(f"Saved {results_path}")


if __name__ == "__main__":
    main()
