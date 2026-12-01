from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image

from mediaos.asset_pipeline import AssetPipelineError, generate_scene_assets, prepare_scene_tasks
from mediaos.models import ApprovalState, Product, StoryDraft, StoryboardShot, RightsStatus


def draft():
    product = Product(name="Himalayan pink salt", verified_facts=["Sourced in Pakistan"])
    return StoryDraft(
        product_id=product.id, title="Salt story", angle="origin", source_fact="Sourced in Pakistan",
        hook="Discover the story", script="A short story", target_duration_seconds=8,
        storyboard=[
            StoryboardShot(shot_number=1, start_seconds=0, duration_seconds=4, voiceover="First", visual_prompt="Salt crystals macro"),
            StoryboardShot(shot_number=2, start_seconds=4, duration_seconds=4, voiceover="Second", visual_prompt="Salt landscape"),
        ],
    )


def png_bytes():
    image = Image.new("RGB", (512, 512), (180, 160, 130))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


class FakeProvider:
    def __init__(self):
        self.calls = []
        self.results = {}

    def generate(self, prompt, negative_prompt="", references=None):
        job = str(len(self.calls) + 1)
        self.calls.append((prompt, negative_prompt))
        self.results[job] = png_bytes()
        return job

    def fetch_result(self, job_id):
        return self.results[job_id]


def test_prepare_scene_tasks_is_prompt_only():
    plan = prepare_scene_tasks(draft())
    assert plan.generation_status == "prompts_only"
    assert len(plan.scenes) == 2
    assert "Salt crystals macro" in plan.scenes[0].prompt


def test_generation_saves_qa_passed_pending_assets(tmp_path):
    provider = FakeProvider()
    records = generate_scene_assets(draft(), uuid4(), provider, tmp_path)
    assert len(records) == 2
    assert len(provider.calls) == 2
    for record in records:
        path = Path(record.prompt_or_description)
        assert path.is_file()
        assert record.asset_type == "image_file"
        assert record.approval == ApprovalState.PENDING
        assert record.provenance.status == RightsStatus.UNREVIEWED
        assert record.provenance.publication_allowed is False
        assert record.provenance.training_allowed is False
        assert record.quality_status == "passed"
        assert record.image_width == 512 and record.image_height == 512
        assert len(record.sha256) == 64
        assert record.shot_number in {1, 2}


def test_invalid_image_is_rejected(tmp_path):
    class BadProvider(FakeProvider):
        def fetch_result(self, job_id):
            return b"not-an-image"

    with pytest.raises(AssetPipelineError, match="technical image QA"):
        generate_scene_assets(draft(), uuid4(), BadProvider(), tmp_path)


def test_generation_stops_after_provider_failure(tmp_path):
    class FailingProvider(FakeProvider):
        def generate(self, prompt, negative_prompt="", references=None):
            if self.calls:
                raise RuntimeError("provider failure")
            return super().generate(prompt, negative_prompt, references)

    provider = FailingProvider()
    with pytest.raises(RuntimeError, match="provider failure"):
        generate_scene_assets(draft(), uuid4(), provider, tmp_path)
    assert len(provider.calls) == 1


def test_generation_can_resume_only_missing_scene_numbers(tmp_path):
    provider = FakeProvider()
    records = generate_scene_assets(draft(), uuid4(), provider, tmp_path, completed_shot_numbers={1})
    assert len(records) == 1
    assert len(provider.calls) == 1
    assert "Salt landscape" in provider.calls[0][0]
    assert records[0].shot_number == 2
