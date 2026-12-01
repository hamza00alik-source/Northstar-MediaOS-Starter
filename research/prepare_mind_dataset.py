"""Build source-level train/validation/evaluation splits from an approved manifest.

Expected source files: <source_dir>/<source_id>.txt. The SHA-256 in the manifest
must match each source file. Only rows marked approved with ML permission=yes
are admitted. No network access or automatic downloading occurs.
"""
import argparse
import csv
import hashlib
import random
import re
from pathlib import Path


def build(manifest: Path, source_dir: Path, output_dir: Path, seed: int = 42, validation_source_id: str | None = None, evaluation_source_id: str | None = None):
    with manifest.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    required = {"source_id", "content_hash_sha256", "ml_training_permission", "rights_status"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError(f"Manifest is missing required columns: {sorted(required)}")
    approved = []
    seen_ids = set()
    for row in rows:
        if row.get("rights_status", "").strip().lower() != "approved":
            continue
        if row.get("ml_training_permission", "").strip().lower() != "yes":
            continue
        source_id = row.get("source_id", "").strip()
        expected_hash = row.get("content_hash_sha256", "").strip().lower()
        if not source_id or not expected_hash:
            raise ValueError("Approved rows require source_id and content_hash_sha256")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", source_id) or source_id in {".", ".."}:
            raise ValueError(f"Unsafe or invalid source_id: {source_id!r}")
        if source_id in seen_ids:
            raise ValueError(f"Duplicate approved source_id: {source_id}")
        if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
            raise ValueError(f"Invalid SHA-256 value for source {source_id}")
        seen_ids.add(source_id)
        path = source_dir / f"{source_id}.txt"
        if not path.is_file():
            raise FileNotFoundError(f"Missing source file: {path}")
        raw = path.read_bytes()
        actual_hash = hashlib.sha256(raw).hexdigest()
        if actual_hash != expected_hash:
            raise ValueError(f"SHA-256 mismatch for source {source_id}")
        content = raw.decode("utf-8").strip()
        if len(content.encode("utf-8")) < 256:
            raise ValueError(f"Source {source_id} is too short (minimum 256 bytes)")
        approved.append((source_id, content))
    if len(approved) < 3:
        raise ValueError("At least 3 approved, hash-verified source documents are required")
    if validation_source_id or evaluation_source_id:
        ids = {sid for sid, _ in approved}
        if not validation_source_id or not evaluation_source_id:
            raise ValueError("Both validation_source_id and evaluation_source_id are required for a fixed fold")
        if validation_source_id == evaluation_source_id:
            raise ValueError("Validation and evaluation source IDs must differ")
        if validation_source_id not in ids or evaluation_source_id not in ids:
            raise ValueError("Requested validation/evaluation source ID is not an approved source")
        groups = {
            "train": [item for item in approved if item[0] not in {validation_source_id, evaluation_source_id}],
            "validation": [item for item in approved if item[0] == validation_source_id],
            "evaluation": [item for item in approved if item[0] == evaluation_source_id],
        }
    else:
        random.Random(seed).shuffle(approved)
        n = len(approved)
        n_train = max(1, int(n * 0.8))
        n_val = max(1, int(n * 0.1))
        if n_train + n_val >= n:
            n_train = n - 2
            n_val = 1
        groups = {
            "train": approved[:n_train],
            "validation": approved[n_train:n_train+n_val],
            "evaluation": approved[n_train+n_val:],
        }
    sizes = {name: sum(len(body.encode("utf-8")) for _, body in docs) for name, docs in groups.items()}
    if sizes["train"] < 2048:
        raise ValueError("Approved training split must contain at least 2,048 UTF-8 bytes")
    if sizes["validation"] <= 129 or sizes["evaluation"] <= 129:
        raise ValueError("Validation and evaluation splits must each exceed 129 UTF-8 bytes")
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, docs in groups.items():
        text = "\n\n".join(f"[SOURCE {sid}]\n{body}" for sid, body in docs) + "\n"
        (output_dir / f"{name}.txt").write_text(text, encoding="utf-8")
        (output_dir / f"{name}_sources.txt").write_text("\n".join(sid for sid, _ in docs) + "\n", encoding="utf-8")
    return {name: [sid for sid, _ in docs] for name, docs in groups.items()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("research/data/prepared"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--validation-source-id")
    parser.add_argument("--evaluation-source-id")
    args = parser.parse_args()
    groups = build(args.manifest, args.source_dir, args.output_dir, args.seed, args.validation_source_id, args.evaluation_source_id)
    for name, ids in groups.items():
        print(f"{name}: {len(ids)} source(s)")
    print(f"Prepared source-disjoint splits in {args.output_dir}")


if __name__ == "__main__":
    main()
