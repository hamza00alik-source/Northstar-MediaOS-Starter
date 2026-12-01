import csv
import hashlib
from pathlib import Path

import pytest

from research.prepare_mind_dataset import build

def test_builder_requires_approved_rights_and_splits_by_source(tmp_path):
    source_dir = tmp_path / "sources"
    source_dir.mkdir()
    rows = []
    for i in range(10):
        content = (f"Document {i}. Northstar original training material. " * 20).encode()
        (source_dir / f"src{i}.txt").write_bytes(content)
        rows.append({
            "source_id": f"src{i}",
            "content_hash_sha256": hashlib.sha256(content).hexdigest(),
            "ml_training_permission": "yes",
            "rights_status": "approved",
        })
    rows.append({"source_id":"pending","content_hash_sha256":"0"*64,"ml_training_permission":"yes","rights_status":"pending"})
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["source_id","content_hash_sha256","ml_training_permission","rights_status"])
        writer.writeheader()
        writer.writerows(rows)
    output = tmp_path / "prepared"
    groups = build(manifest, source_dir, output, seed=7)
    assert set(groups) == {"train", "validation", "evaluation"}
    assert len(set(groups["train"]) & set(groups["validation"])) == 0
    assert len(set(groups["train"]) & set(groups["evaluation"])) == 0
    assert len(set(groups["validation"]) & set(groups["evaluation"])) == 0
    assert "pending" not in sum(groups.values(), [])

def test_builder_rejects_hash_mismatch(tmp_path):
    source_dir = tmp_path / "sources"
    source_dir.mkdir()
    rows = []
    for i in range(3):
        content = (f"Original source {i}. " * 30).encode()
        (source_dir / f"src{i}.txt").write_bytes(content)
        rows.append({"source_id":f"src{i}","content_hash_sha256":"0"*64,"ml_training_permission":"yes","rights_status":"approved"})
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        build(manifest, source_dir, tmp_path / "out")


def test_builder_rejects_unsafe_source_id_before_reading_file(tmp_path):
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["source_id", "content_hash_sha256", "ml_training_permission", "rights_status"])
        writer.writeheader()
        writer.writerow({"source_id": "../outside", "content_hash_sha256": "a" * 64, "ml_training_permission": "yes", "rights_status": "approved"})
    with pytest.raises(ValueError, match="Unsafe or invalid source_id"):
        build(manifest, tmp_path, tmp_path / "out")


def test_builder_rejects_duplicate_approved_source_ids(tmp_path):
    source_dir = tmp_path / "sources"
    source_dir.mkdir()
    content = ("Northstar original source material. " * 20).encode()
    (source_dir / "same.txt").write_bytes(content)
    row = {"source_id": "same", "content_hash_sha256": hashlib.sha256(content).hexdigest(), "ml_training_permission": "yes", "rights_status": "approved"}
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        writer.writeheader()
        writer.writerows([row, row])
    with pytest.raises(ValueError, match="Duplicate approved source_id"):
        build(manifest, source_dir, tmp_path / "out")


def test_builder_rejects_missing_required_manifest_columns(tmp_path):
    manifest = tmp_path / "manifest.csv"
    manifest.write_text("source_id,rights_status\ns1,approved\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Manifest is missing required columns"):
        build(manifest, tmp_path, tmp_path / "out")

def test_builder_supports_explicit_source_rotating_fold(tmp_path):
    source_dir = tmp_path / "sources"
    source_dir.mkdir()
    rows = []
    for i in range(3):
        content = (f"Approved Northstar source {i}. " * 100).encode()
        (source_dir / f"src{i}.txt").write_bytes(content)
        rows.append({
            "source_id": f"src{i}",
            "content_hash_sha256": hashlib.sha256(content).hexdigest(),
            "ml_training_permission": "yes",
            "rights_status": "approved",
        })
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    groups = build(
        manifest, source_dir, tmp_path / "fold",
        validation_source_id="src1", evaluation_source_id="src2",
    )
    assert groups == {
        "train": ["src0"],
        "validation": ["src1"],
        "evaluation": ["src2"],
    }


def test_builder_requires_both_fixed_fold_sources(tmp_path):
    source_dir = tmp_path / "sources"
    source_dir.mkdir()
    rows = []
    for i in range(3):
        content = (f"Approved source {i}. " * 30).encode()
        (source_dir / f"src{i}.txt").write_bytes(content)
        rows.append({
            "source_id": f"src{i}",
            "content_hash_sha256": hashlib.sha256(content).hexdigest(),
            "ml_training_permission": "yes",
            "rights_status": "approved",
        })
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="Both validation_source_id"):
        build(
            manifest, source_dir, tmp_path / "out",
            validation_source_id="src1",
        )
