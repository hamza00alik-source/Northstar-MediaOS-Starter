import pytest

torch = pytest.importorskip("torch")

from research.run_mind_generation_benchmark import BigramSampler, PROMPTS, diagnostics


def test_generation_prompts_are_evaluation_only_and_cover_three_tasks():
    assert len(PROMPTS) == 3
    assert {item["category"] for item in PROMPTS} == {
        "product_storytelling", "short_form_video", "buyer_communication"
    }
    assert all("prompt" in item for item in PROMPTS)


def test_diagnostics_are_bounded_and_report_repetition():
    result = diagnostics("hello hello hello")
    assert result["word_count"] == 3
    assert 0 <= result["unique_word_ratio"] <= 1
    assert 0 <= result["repeated_4gram_ratio"] <= 1
    assert result["replacement_character_count"] == 0


def test_bigram_sampler_is_reproducible_and_preserves_prompt_prefix():
    sampler = BigramSampler(b"northstar stories repeat northstar stories repeat")
    first = sampler.generate("Story:", max_new_bytes=40, seed=17)
    second = sampler.generate("Story:", max_new_bytes=40, seed=17)
    assert first == second
    assert first.startswith("Story:")


def test_bigram_sampler_rejects_empty_training_data():
    with pytest.raises(ValueError, match="empty"):
        BigramSampler(b"")


def test_generation_cli_writes_reproducible_samples_and_blank_review_sheet(tmp_path, monkeypatch):
    import csv
    import json
    import sys

    from research.northstar_mind import MindConfig, NorthstarMind, save_checkpoint
    from research.run_mind_generation_benchmark import main

    checkpoint = tmp_path / "tiny.pt"
    corpus = tmp_path / "training.txt"
    output_dir = tmp_path / "results"
    corpus.write_bytes(b"northstar approved training text " * 20)

    model = NorthstarMind(
        MindConfig(block_size=32, embedding_dim=16, heads=4, layers=1, dropout=0.0)
    )
    save_checkpoint(model, checkpoint)

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_mind_generation_benchmark.py",
            str(checkpoint),
            str(corpus),
            "--output-dir",
            str(output_dir),
            "--seed",
            "11",
            "--max-new-tokens",
            "4",
            "--top-k",
            "5",
        ],
    )
    main()

    jsonl_path = output_dir / "mind_generation_samples.jsonl"
    review_path = output_dir / "mind_generation_review.csv"
    records = [json.loads(line) for line in jsonl_path.read_text(encoding="utf-8").splitlines()]
    assert len(records) == 3
    assert all(record["evaluation_only_not_training_data"] is True for record in records)
    assert all(record["checkpoint_sha256"] for record in records)
    assert all(record["training_corpus_sha256"] for record in records)
    assert all(record["neural_output"].startswith(record["prompt"]) for record in records)

    with review_path.open(newline="", encoding="utf-8") as handle:
        review_rows = list(csv.DictReader(handle))
    assert len(review_rows) == 3
    assert all(row["neural_coherence_1to5"] == "" for row in review_rows)
    assert all(row["baseline_editorial_usefulness_1to5"] == "" for row in review_rows)
