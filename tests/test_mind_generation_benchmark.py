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
