import pytest

torch = pytest.importorskip("torch")
from research.northstar_mind import MindConfig, NorthstarMind

def test_tiny_transformer_forward_and_loss():
    model = NorthstarMind(MindConfig(block_size=16, embedding_dim=32, heads=4, layers=1, dropout=0))
    x = torch.randint(0, 256, (2, 12))
    logits, loss = model(x, x)
    assert logits.shape == (2, 12, 256)
    assert loss is not None and torch.isfinite(loss)

def test_rejects_sequence_longer_than_context():
    model = NorthstarMind(MindConfig(block_size=8, embedding_dim=32, heads=4, layers=1))
    with pytest.raises(ValueError, match="block_size"):
        model(torch.randint(0, 256, (1, 9)))
