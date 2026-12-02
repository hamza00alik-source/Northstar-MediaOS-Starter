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
        {"learning_rate": 0.001, "trained_northstar_nats_per_byte": 2.5,
         "training_unigram_nats_per_byte": 3.0, "training_bigram_nats_per_byte": 2.8,
         "trained_minus_best_baseline_nats_per_byte": -0.3},
        {"learning_rate": 0.001, "trained_northstar_nats_per_byte": 3.1,
         "training_unigram_nats_per_byte": 3.0, "training_bigram_nats_per_byte": 2.8,
         "trained_minus_best_baseline_nats_per_byte": 0.3},
        {"learning_rate": 0.0001, "trained_northstar_nats_per_byte": 3.2,
         "training_unigram_nats_per_byte": 3.0, "training_bigram_nats_per_byte": 2.8,
         "trained_minus_best_baseline_nats_per_byte": 0.4},
    ]
    result = recipe_sweep.aggregate(rows)
    assert [item["learning_rate"] for item in result] == [0.0001, 0.001]
    assert result[1]["runs"] == 2
    assert result[1]["neural_wins"] == 1
    assert result[1]["mean_gap_to_best_baseline"] == 0.0
