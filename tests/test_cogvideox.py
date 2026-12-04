import hashlib

import pytest

from mediaos.cogvideox import (
    CogVideoXBlocked,
    CogVideoXConfig,
    CogVideoXError,
    generate_video,
)


class FakeGenerator:
    def __init__(self, device):
        self.device = device
        self.seed = None

    def manual_seed(self, seed):
        self.seed = seed
        return self


class FakeTorch:
    float16 = "float16"
    float32 = "float32"

    class cuda:
        @staticmethod
        def is_available():
            return False

    Generator = FakeGenerator


class FakeVAE:
    def __init__(self):
        self.sliced = False
        self.tiled = False

    def enable_slicing(self):
        self.sliced = True

    def enable_tiling(self):
        self.tiled = True


class FakePipeline:
    def __init__(self):
        self.tokenizer = lambda prompt, **kwargs: {"input_ids": [1, 2, 3]}
        self.vae = FakeVAE()
        self.device = None
        self.calls = []

    def to(self, device):
        self.device = device

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return type("Result", (), {"frames": [["frame-a", "frame-b"]]})()


def fake_export(frames, path, fps):
    assert frames == ["frame-a", "frame-b"]
    assert fps == 8
    with open(path, "wb") as stream:
        stream.write(b"\x00\x00\x00\x18ftypisom" + b"x" * 2048)


def test_checkpoint_is_fixed_to_reviewed_open_model():
    with pytest.raises(CogVideoXBlocked, match="reviewed checkpoint"):
        CogVideoXConfig(model_id="some-other/model").validate()


def test_download_is_opt_in():
    with pytest.raises(CogVideoXBlocked, match="downloads are disabled"):
        CogVideoXConfig(local_files_only=False).validate()


def test_cpu_is_blocked_without_explicit_slow_cpu_opt_in():
    with pytest.raises(CogVideoXBlocked, match="extremely slow"):
        generate_video(
            "A cinematic shot of a mountain lake",
            config=CogVideoXConfig(device="cpu"),
            pipeline=FakePipeline(),
            torch_module=FakeTorch,
            export_fn=fake_export,
        )


def test_generates_receipt_for_real_mp4_export(tmp_path):
    pipeline = FakePipeline()
    config = CogVideoXConfig(
        output_dir=str(tmp_path),
        device="cpu",
        allow_slow_cpu=True,
        seed=123,
        steps=3,
    )
    receipt = generate_video(
        "A cinematic shot of a mountain lake",
        config=config,
        pipeline=pipeline,
        torch_module=FakeTorch,
        export_fn=fake_export,
    )
    output = tmp_path / "cogvideox-123.mp4"
    assert output.is_file()
    assert receipt["generation_mode"] == "local_neural_text_to_video"
    assert receipt["hosted_inference"] is False
    assert receipt["model_id"] == "zai-org/CogVideoX-2b"
    assert receipt["duration_seconds"] == 49 / 8
    assert receipt["sha256"] == hashlib.sha256(output.read_bytes()).hexdigest()
    assert (tmp_path / "cogvideox-123.receipt.json").is_file()
    assert pipeline.device == "cpu"
    assert pipeline.vae.sliced and pipeline.vae.tiled
    assert pipeline.calls[0]["num_frames"] == 49
    assert pipeline.calls[0]["generator"].seed == 123


def test_refuses_to_overwrite_existing_video(tmp_path):
    output = tmp_path / "cogvideox-7.mp4"
    output.write_bytes(b"existing")
    with pytest.raises(CogVideoXBlocked, match="overwrite"):
        generate_video(
            "A cinematic shot of a mountain lake",
            config=CogVideoXConfig(
                output_dir=str(tmp_path), device="cpu",
                allow_slow_cpu=True, seed=7, steps=2
            ),
            pipeline=FakePipeline(),
            torch_module=FakeTorch,
            export_fn=fake_export,
        )
    assert output.read_bytes() == b"existing"


def test_rejects_empty_prompt():
    with pytest.raises(ValueError, match="non-empty"):
        generate_video("   ", pipeline=FakePipeline(), torch_module=FakeTorch, export_fn=fake_export)


def test_rejects_long_prompt_before_model_call(tmp_path):
    pipeline = FakePipeline()
    pipeline.tokenizer = lambda prompt, **kwargs: {"input_ids": list(range(227))}
    with pytest.raises(ValueError, match="226-token"):
        generate_video(
            "too long",
            config=CogVideoXConfig(
                output_dir=str(tmp_path), device="cpu", allow_slow_cpu=True
            ),
            pipeline=pipeline,
            torch_module=FakeTorch,
            export_fn=fake_export,
        )


def test_invalid_mp4_is_removed(tmp_path):
    def bad_export(frames, path, fps):
        with open(path, "wb") as stream:
            stream.write(b"not-an-mp4" + b"x" * 2048)

    with pytest.raises(CogVideoXError, match="not an MP4"):
        generate_video(
            "A cinematic shot of a mountain lake",
            config=CogVideoXConfig(
                output_dir=str(tmp_path), device="cpu", allow_slow_cpu=True
            ),
            pipeline=FakePipeline(),
            torch_module=FakeTorch,
            export_fn=bad_export,
        )
    assert not (tmp_path / "cogvideox-42.mp4").exists()
