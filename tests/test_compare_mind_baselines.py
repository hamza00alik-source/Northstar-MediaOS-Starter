import math

import pytest

from research.compare_mind_baselines import count_baselines


def test_count_baselines_are_finite_and_positive():
    train = b"abababababababab"
    held_out = b"abababab"
    unigram, bigram = count_baselines(train, held_out)
    assert math.isfinite(unigram)
    assert math.isfinite(bigram)
    assert unigram > 0
    assert bigram > 0


def test_bigram_learns_repeated_transition_better_than_unigram():
    train = b"abababababababab" * 10
    held_out = b"abababababab"
    unigram, bigram = count_baselines(train, held_out)
    assert bigram < unigram


@pytest.mark.parametrize("alpha", [0, -1, float("nan"), float("inf")])
def test_count_baselines_reject_invalid_smoothing(alpha):
    with pytest.raises(ValueError, match="alpha"):
        count_baselines(b"training", b"held out", alpha)


def test_count_baselines_reject_empty_or_too_short_corpora():
    with pytest.raises(ValueError, match="non-empty"):
        count_baselines(b"", b"ab")
    with pytest.raises(ValueError, match=">=2"):
        count_baselines(b"training", b"a")
