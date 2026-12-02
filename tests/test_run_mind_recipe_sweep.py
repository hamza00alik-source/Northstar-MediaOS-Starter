import csv
import hashlib
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "recipe_sweep", Path(__file__).resolve().parents[1] / "research" / "run_mind_recipe_sweep.py"
)
recipe_sweep = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(recipe_sweep)


def test_parse_metrics_requires_comparable_baselines():
    output = """
trained_northstar_nats_per_byte=2.8
training_unigram_nats_per_byte=3.1
training_bigram_nats_per_byte=2.7
best_baseline_nats_per_byte=2.7
trained_minus_best_baseline_nats_per_byte=0.1
"""
    metrics = recipe_sweep.parse_metrics(output)
    assert metrics["trained_northstar_nats_per_byte"] == 2.8
    assert metrics["trained_minus_best_baseline_nats_per_byte"] == 0.1


def test_parse_metrics_rejects_incomplete_comparison():
    try:
        recipe_sweep.parse_metrics("trained_northstar_nats_per_byte=2.8")
    except RuntimeError as exc:
        assert "missing" in str(exc).lower()
    else:
        raise AssertionError("Incomplete comparison must fail closed")


def test_aggregate_groups_by_learning_rate_and_counts_wins():
    rows = [
        {"learning_rate": 0.001, "block_size": 128, "trained_northstar_nats_per_byte": 2.5,
         "best_validation_loss": 2.4, "training_bigram_nats_per_byte": 2.8,
         "trained_minus_best_baseline_nats_per_byte": -0.3},
        {"learning_rate": 0.001, "block_size": 128, "trained_northstar_nats_per_byte": 3.1,
         "best_validation_loss": 2.8, "training_bigram_nats_per_byte": 2.8,
         "trained_minus_best_baseline_nats_per_byte": 0.3},
        {"learning_rate": 0.002, "block_size": 128, "trained_northstar_nats_per_byte": 3.2,
         "best_validation_loss": 2.9, "training_bigram_nats_per_byte": 2.8,
         "trained_minus_best_baseline_nats_per_byte": 0.4},
    ]
    result = recipe_sweep.aggregate(rows)
    assert [item["learning_rate"] for item in result] == [0.001, 0.002]
    assert result[0]["runs"] == 2
    assert result[0]["neural_wins"] == 1
    assert result[0]["mean_gap_to_best_baseline"] == 0.0


def test_write_fold_trains_on_two_sources_and_evaluates_third(tmp_path):
    sources = {
        "source_a": b"A" * 3000,
        "source_b": b"B" * 3200,
        "source_c": b"C" * 3400,
    }
    train, validation, evaluation, train_ids = recipe_sweep.write_fold(
        sources, "source_c", tmp_path
    )
    assert train_ids == ["source_a", "source_b"]
    assert b"SOURCE source_a" in train.read_bytes()
    assert b"SOURCE source_b" in train.read_bytes()
    assert b"SOURCE source_c" not in train.read_bytes()
    assert b"SOURCE source_c" in evaluation.read_bytes()
    assert len(validation.read_bytes()) > 129
    assert b"SOURCE source_c" not in validation.read_bytes()


def test_approved_sources_checks_manifest_hashes_and_permissions(tmp_path):
    source_dir = tmp_path / "sources"
    source_dir.mkdir()
    rows = []
    for source_id, body in [
        ("a", b"A" * 300), ("b", b"B" * 300), ("c", b"C" * 300)
    ]:
        (source_dir / f"{source_id}.txt").write_bytes(body)
        rows.append({
            "source_id": source_id,
            "content_hash_sha256": hashlib.sha256(body).hexdigest(),
            "rights_status": "approved",
            "ml_training_permission": "yes",
        })
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    admitted = recipe_sweep.approved_sources(manifest, source_dir)
    assert list(admitted) == ["a", "b", "c"]
    (source_dir / "a.txt").write_bytes(b"X" * 300)
    try:
        recipe_sweep.approved_sources(manifest, source_dir)
    except ValueError as exc:
        assert "SHA-256 mismatch" in str(exc)
    else:
        raise AssertionError("Modified approved source must fail closed")
