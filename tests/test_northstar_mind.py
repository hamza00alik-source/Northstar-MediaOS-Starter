import pytest

torch = pytest.importorskip("torch")
from research.northstar_mind import MindConfig, NorthstarMind, load_checkpoint, save_checkpoint


def small_model():
    return NorthstarMind(MindConfig(block_size=16, embedding_dim=32, heads=4, layers=1, dropout=0))


def test_tiny_transformer_forward_and_loss():
    model = small_model()
    x = torch.randint(0, 256, (2, 12))
    logits, loss = model(x, x)
    assert logits.shape == (2, 12, 256)
    assert loss is not None and torch.isfinite(loss)


def test_rejects_sequence_longer_than_context():
    model = small_model()
    model.config.block_size = 8
    with pytest.raises(ValueError, match="block_size"):
        model(torch.randint(0, 256, (1, 9)))


def test_causal_attention_does_not_leak_future_tokens():
    model = small_model().eval()
    first = torch.tensor([[10, 11, 12, 13]])
    changed_future = torch.tensor([[10, 11, 99, 100]])
    with torch.no_grad():
        logits_a, _ = model(first)
        logits_b, _ = model(changed_future)
    assert torch.allclose(logits_a[:, :2, :], logits_b[:, :2, :], atol=1e-6)


def test_checkpoint_round_trip_preserves_logits(tmp_path):
    model = small_model().eval()
    checkpoint = tmp_path / "mind.pt"
    save_checkpoint(model, checkpoint, step=17)
    restored = load_checkpoint(checkpoint)
    tokens = torch.tensor([[65, 66, 67]])
    with torch.no_grad():
        expected, _ = model(tokens)
        actual, _ = restored(tokens)
    assert torch.allclose(expected, actual, atol=1e-6)
