import pytest

torch = pytest.importorskip("torch")

from research.evaluate_northstar_mind import evaluate
from research.northstar_mind import MindConfig, NorthstarMind


def tiny_model():
    return NorthstarMind(
        MindConfig(block_size=16, embedding_dim=32, heads=4, layers=1, dropout=0)
    )


def test_evaluate_returns_finite_token_weighted_loss():
    model = tiny_model()
    corpus = (b"Northstar creates original stories. " * 8)
    loss = evaluate(model, corpus)
    assert isinstance(loss, float)
    assert torch.isfinite(torch.tensor(loss))


def test_evaluate_supports_overlapping_windows():
    model = tiny_model()
    corpus = (b"Independent evaluation material. " * 8)
    loss = evaluate(model, corpus, stride=8)
    assert torch.isfinite(torch.tensor(loss))


@pytest.mark.parametrize("stride", [0, -1, 17, 32])
def test_evaluate_rejects_invalid_stride(stride):
    model = tiny_model()
    with pytest.raises(ValueError, match="stride"):
        evaluate(model, b"x" * 80, stride=stride)


def test_evaluate_rejects_corpus_not_longer_than_context():
    model = tiny_model()
    with pytest.raises(ValueError, match="exceed"):
        evaluate(model, b"x" * 16)
