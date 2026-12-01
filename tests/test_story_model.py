import pytest

from research.northstar_story_model import FEATURE_NAMES, StoryScoreModel, extract_features, train


def test_feature_vector_has_stable_schema():
    assert len(extract_features("Did you know? Discover this product.")) == len(FEATURE_NAMES)


def test_untrained_model_refuses_to_score():
    with pytest.raises(RuntimeError, match="not been trained"):
        StoryScoreModel().predict("A draft")


def test_training_requires_human_ratings():
    with pytest.raises(ValueError, match="At least 20"):
        train([("sample", 70)])


def test_trained_model_round_trip(tmp_path):
    rows = [(f"Did you know? Product story number {i}. Discover more.", float(40 + i))
            for i in range(20)]
    model = train(rows, epochs=5)
    path = tmp_path / "storyscore.json"
    model.save(path)
    loaded = StoryScoreModel.load(path)
    assert loaded.trained is True
    assert 0 <= loaded.predict("A short product story. Follow us.")["score"] <= 100
