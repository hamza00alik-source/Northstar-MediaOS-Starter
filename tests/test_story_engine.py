from mediaos.models import Product
from mediaos.story_engine import generate_distinct_stories, similarity


def test_generates_script_and_timed_storyboard():
    product = Product(name="Pink salt", verified_facts=["It is mined in Pakistan."])
    drafts = generate_distinct_stories(product, 3, 25, [])
    assert len(drafts) == 3
    for draft in drafts:
        assert draft.source_fact in draft.script
        assert sum(shot.duration_seconds for shot in draft.storyboard) == 25
        assert draft.storyboard[0].start_seconds == 0
        assert draft.storyboard[-1].start_seconds + draft.storyboard[-1].duration_seconds == 25


def test_duplicate_detection_uses_text_similarity():
    assert similarity("Pink salt: Origin", "pink salt origin") > 0.78


def test_existing_drafts_are_skipped():
    product = Product(name="Rice", verified_facts=["A verified fact about rice."])
    previous = generate_distinct_stories(product, 1, 20, [])
    next_batch = generate_distinct_stories(product, 1, 20, previous)
    assert next_batch
    assert next_batch[0].title != previous[0].title


def test_no_verified_facts_is_rejected():
    product = Product(name="Product")
    try:
        generate_distinct_stories(product, 1, 20, [])
    except ValueError as exc:
        assert "verified product fact" in str(exc)
    else:
        raise AssertionError("Expected missing facts to be rejected")
