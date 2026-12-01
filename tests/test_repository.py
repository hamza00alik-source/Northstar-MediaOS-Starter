from uuid import uuid4
from mediaos.models import Campaign, Product, StoryIdea
from mediaos.repository import Repository


def test_product_persists_after_repository_restart(tmp_path):
    database = tmp_path / "mediaos.sqlite3"
    product = Product(name="Himalayan pink salt", verified_facts=["Fact checked"])
    Repository(database).save("products", product)
    assert Repository(database).get("products", product.id) == product


def test_campaign_and_story_are_persisted(tmp_path):
    database = tmp_path / "mediaos.sqlite3"
    repository = Repository(database)
    product = repository.save("products", Product(name="Rice"))
    campaign = repository.save("campaigns", Campaign(name="Rice origin stories", product_id=product.id))
    story = repository.save("stories", StoryIdea(product_id=product.id, campaign_id=campaign.id,
                                                  title="From field to table", angle="Traceability"))
    reopened = Repository(database)
    assert reopened.list("campaigns") == [campaign]
    assert reopened.list("stories") == [story]


def test_missing_record_returns_none(tmp_path):
    assert Repository(tmp_path / "mediaos.sqlite3").get("products", uuid4()) is None
