"""Deterministic, zero-API story drafting from user-supplied verified facts."""
import re
from difflib import SequenceMatcher
from mediaos.models import Product, StoryDraft, StoryboardShot

ANGLE_TEMPLATES = [
    ("Origin", "Where does {product} begin?"),
    ("Journey", "Follow the journey of {product}."),
    ("Detail", "Look closer at one verified detail about {product}."),
    ("Buyer guide", "What should a buyer know about {product}?"),
    ("Behind the product", "A closer look behind {product}."),
    ("Myth check", "Separate a verified fact about {product} from assumptions."),
    ("Quality lens", "How can buyers evaluate {product}?"),
    ("Trade perspective", "What does this detail mean for a business buyer of {product}?"),
    ("Everyday connection", "Connect {product} to its place in everyday life."),
    ("One fact", "One useful fact about {product}, explained simply."),
    ("From source to market", "Connect the source detail to the market for {product}."),
    ("Question-led", "A question buyers can ask about {product}."),
]


def _tokens(value: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", value.lower()))


def similarity(left: str, right: str) -> float:
    a, b = _tokens(left), _tokens(right)
    jaccard = len(a & b) / len(a | b) if a | b else 1.0
    sequence = SequenceMatcher(None, left.lower(), right.lower()).ratio()
    return max(jaccard, sequence)


def _split_duration(total: int, count: int) -> list[int]:
    base, remainder = divmod(total, count)
    return [base + (1 if i < remainder else 0) for i in range(count)]


def build_story(product: Product, fact: str, template_index: int, duration: int) -> StoryDraft:
    angle, hook_template = ANGLE_TEMPLATES[template_index % len(ANGLE_TEMPLATES)]
    hook = hook_template.format(product=product.name)
    beats = [
        (f"Have you ever wondered about {product.name}?", "Open with a visually clear product hero shot."),
        (fact, f"Show an original visual illustrating only this verified detail: {fact}"),
        (f"That is one detail worth knowing about {product.name}. What would you like to learn next?",
         "Close with clean product framing and space for a short call to action."),
    ]
    durations = _split_duration(duration, len(beats))
    cursor, shots = 0, []
    for index, ((voiceover, visual), seconds) in enumerate(zip(beats, durations), start=1):
        shots.append(StoryboardShot(shot_number=index, start_seconds=cursor,
                                    duration_seconds=seconds, voiceover=voiceover,
                                    visual_prompt=visual))
        cursor += seconds
    return StoryDraft(product_id=product.id, title=f"{product.name}: {angle}",
                      angle=angle, source_fact=fact, hook=hook,
                      script=" ".join(beat[0] for beat in beats),
                      target_duration_seconds=duration, storyboard=shots)


def generate_distinct_stories(product: Product, count: int, duration: int,
                              existing: list[StoryDraft], campaign_id=None) -> list[StoryDraft]:
    if not product.verified_facts:
        raise ValueError("Add at least one verified product fact before generating stories.")
    output = []
    seen = [f"{item.title} {item.angle} {item.source_fact}" for item in existing]
    for template_index in range(len(ANGLE_TEMPLATES)):
        if len(output) >= count:
            break
        fact = product.verified_facts[template_index % len(product.verified_facts)]
        draft = build_story(product, fact, template_index, duration)
        draft.campaign_id = campaign_id
        candidate = f"{draft.title} {draft.angle} {draft.source_fact}"
        best = max((similarity(candidate, old) for old in seen), default=0.0)
        if best >= 0.78:
            continue
        draft.duplicate_score = round(best, 3)
        output.append(draft)
        seen.append(candidate)
    return output
