import pytest

# The generic test job intentionally has no PyTorch extra installed. These
# tokenizer invariants run in the dedicated Northstar Mind CPU test job.
pytest.importorskip("torch")

from research.run_mind_tokenizer_ablation import BytePairTokenizer


def test_bpe_round_trip_preserves_arbitrary_bytes():
    raw = "Northstar — media workflow\nPakistani pink salt\x00".encode("utf-8")
    tokenizer = BytePairTokenizer.train(raw, target_vocab=320)
    assert tokenizer.decode(tokenizer.encode(raw)).encode("utf-8") == raw


def test_bpe_training_is_deterministic_and_bounded():
    raw = (b"northstar media production workflow " * 80) + bytes(range(256))
    first = BytePairTokenizer.train(raw, target_vocab=320)
    second = BytePairTokenizer.train(raw, target_vocab=320)
    assert first.merges == second.merges
    assert first.vocab_size <= 320
    assert first.encode(raw) == second.encode(raw)


def test_bpe_does_not_learn_from_evaluation_bytes():
    train = b"alpha alpha alpha production production"
    heldout = b"secret heldout token sequence"
    tokenizer = BytePairTokenizer.train(train, target_vocab=320)
    learned_merges = list(tokenizer.merges)
    tokenizer.encode(heldout)
    assert tokenizer.merges == learned_merges
    assert tokenizer.decode(tokenizer.encode(heldout)).encode() == heldout
