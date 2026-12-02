from mediaos.models import Product, StoryDraft, StoryboardShot
from mediaos.visual_planning import build_visual_plan


def make_draft():
    product = Product(name="Pink salt", verified_facts=["Mined in Pakistan"])
    return StoryDraft(
        product_id=product.id, title="From mountain to table", angle="Origin",
        source_fact="Mined in Pakistan", hook="Where does it begin?",
        script="A short story.", target_duration_seconds=10,
        storyboard=[
            StoryboardShot(shot_number=1, start_seconds=0, duration_seconds=5,
                           voiceover="From the mountains.", visual_prompt="A wide salt mine landscape"),
            StoryboardShot(shot_number=2, start_seconds=5, duration_seconds=5,
                           voiceover="To your table.", visual_prompt="Salt crystals in a ceramic bowl"),
        ],
    )


def test_visual_plan_has_one_prompt_per_storyboard_shot():
    draft = make_draft()
    plan = build_visual_plan(draft)
    assert len(plan.scenes) == len(draft.storyboard)
    assert [scene.shot_number for scene in plan.scenes] == [1, 2]
    assert all(scene.prompt and scene.negative_prompt for scene in plan.scenes)
    assert plan.scenes[0].framing == "wide establishing composition"
    assert plan.scenes[0].transition_in == "fade from black"
    assert plan.scenes[-1].framing == "premium product hero close-up"
    assert plan.scenes[-1].transition_out == "fade to black"
    assert "Camera movement:" in plan.scenes[0].prompt
    assert plan.generation_status == "prompts_only"


def test_visual_plan_carries_rights_and_claim_guardrails():
    plan = build_visual_plan(make_draft())
    assert any("certifications" in item for item in plan.continuity_bible)
    assert "fake certification marks" in plan.scenes[0].negative_prompt


def test_empty_style_is_rejected():
    import pytest
    with pytest.raises(ValueError, match="cannot be empty"):
        build_visual_plan(make_draft(), "   ")
