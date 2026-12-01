import csv
import hashlib

import pytest

from research.run_mind_cross_validation import load_approved, write_folds


def _write_fixture(tmp_path):
    source_dir = tmp_path / "sources"
    source_dir.mkdir()
    rows = []
    for index in range(3):
        source_id = f"doc_{index}"
        raw = (f"document {index} " + ("northstar research content " * 30)).encode()
        (source_dir / f"{source_id}.txt").write_bytes(raw)
        rows.append({
            "source_id": source_id,
            "content_hash_sha256": hashlib.sha256(raw).hexdigest(),
            "ml_training_permission": "yes",
            "rights_status": "approved",
        })
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return manifest, source_dir


def test_load_approved_hash_verifies_and_ignores_unapproved(tmp_path):
    manifest, source_dir = _write_fixture(tmp_path)
    docs = load_approved(manifest, source_dir)
    assert [source_id for source_id, _ in docs] == ["doc_0", "doc_1", "doc_2"]


def test_load_approved_rejects_hash_mismatch(tmp_path):
    manifest, source_dir = _write_fixture(tmp_path)
    (source_dir / "doc_1.txt").write_text("tampered", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_approved(manifest, source_dir)


def test_write_folds_keeps_train_validation_and_eval_sources_disjoint(tmp_path):
    manifest, source_dir = _write_fixture(tmp_path)
    docs = load_approved(manifest, source_dir)
    folds = write_folds(docs, tmp_path / "folds")
    assert len(folds) == 3
    for fold in folds:
        train = set(fold["train_sources"].split(";"))
        validation = fold["validation_source"]
        evaluation = fold["evaluation_source"]
        assert len(train) == 1
        assert validation not in train
        assert evaluation not in train
        assert validation != evaluation
        assert (tmp_path / "folds" / "splits" / f"fold_{fold['fold']}_evaluation.txt").is_file()


def test_write_folds_requires_three_documents(tmp_path):
    with pytest.raises(ValueError, match="At least three"):
        write_folds([("one", b"x" * 300), ("two", b"y" * 300)], tmp_path)
