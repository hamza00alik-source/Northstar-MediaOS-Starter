"""Local storyboard-to-image prompt planning; no image model or network calls."""
from pydantic import BaseModel, Field
from mediaos.models import StoryDraft


class SceneVisualPlan(BaseModel):
    shot_number: int
    duration_seconds: int
    prompt: str
    negative_prompt: str
    continuity_notes: str


class VisualPlan(BaseModel):
    story_draft_id: str
    product_id: str
    visual_style: str
    continuity_bible: list[str]
    scenes: list[SceneVisualPlan]
    generation_status: str = "prompts_only"


DEFAULT_STYLE = (
    "Premium documentary product cinematography, photorealistic, natural materials, "
    "credible geography, restrained color grading, soft directional light, "
    "high detail, no text, no logos, no watermark."
)


def build_visual_plan(draft: StoryDraft, visual_style: str = DEFAULT_STYLE) -> VisualPlan:
    """Turn an approved or draft storyboard into scene prompts using only supplied text."""
    if not draft.storyboard:
        raise ValueError("A storyboard is required to build a visual plan.")
    style = visual_style.strip()
    if not style:
        raise ValueError("Visual style cannot be empty.")
    bible = [
        "Keep the product appearance, material, color and scale consistent across all scenes.",
        "Use a coherent documentary visual language, lighting direction and color grade.",
        "Do not add labels, certifications, geographic claims, logos or readable text unless supplied and verified.",
        "Do not depict unsupported origin, health, purity, sustainability or quality claims.",
    ]
    scenes = []
    for shot in draft.storyboard:
        prompt = (
            f"{style} Scene {shot.shot_number}: {shot.visual_prompt}. "
            f"Story context: {draft.title}. Source fact: {draft.source_fact}. "
            "Create one clear cinematic composition with a single visual focal point. "
            "Maintain continuity with the other scenes."
        )
        scenes.append(SceneVisualPlan(
            shot_number=shot.shot_number,
            duration_seconds=shot.duration_seconds,
            prompt=prompt,
            negative_prompt=(
                "invented text, misspelled labels, fake certification marks, "
                "unverified claims, distorted objects, duplicate products, watermark, logo"
            ),
            continuity_notes="; ".join(bible[:2]),
        ))
    return VisualPlan(
        story_draft_id=str(draft.id),
        product_id=str(draft.product_id),
        visual_style=style,
        continuity_bible=bible,
        scenes=scenes,
    )
