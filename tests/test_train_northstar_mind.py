"""End-to-end CPU smoke test for the training CLI.

The fixture text is synthetic test data only. It is not a Northstar training
corpus, is not committed as model data, and must not be used to claim quality.
"""
import subprocess
import sys
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")


def test_training_cli_writes_loadable_checkpoint_and_generates(tmp_path):
    root = Path(__file__).resolve().parents[1]
    train = tmp_path / "train.txt"
    validation = tmp_path / "validation.txt"
    output = tmp_path / "mind.pt"
    train.write_text(
        ("Synthetic CPU smoke-test text for pipeline verification. " * 100),
        encoding="utf-8",
    )
    validation.write_text(
        ("Separate synthetic validation fixture for testing only. " * 20),
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            str(root / "research" / "train_northstar_mind.py"),
            str(train),
            "--validation-corpus",
            str(validation),
            "--output",
            str(output),
            "--steps",
            "2",
            "--batch-size",
            "2",
            "--block-size",
            "16",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert output.is_file()

    sys.path.insert(0, str(root))
    from research.northstar_mind import load_checkpoint

    model = load_checkpoint(output)
    generated = model.generate("Northstar:", max_new_tokens=8, top_k=8)
    assert generated.startswith("Northstar:")
    assert len(generated) > len("Northstar:")
