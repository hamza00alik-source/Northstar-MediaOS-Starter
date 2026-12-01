from mediaos.provider_catalog import provider_catalog


def test_cloudflare_is_candidate_only_until_service_terms_are_verified():
    items = provider_catalog()
    assert len(items) == 1
    candidate = items[0]
    assert candidate["provider_id"] == "cloudflare-workers-ai-flux-schnell"
    assert candidate["cost"] == "free"
    assert candidate["enabled"] is False
    assert candidate["generation_allowed"] is False
    assert candidate["terms_reviewed"] is False
    assert candidate["commercial_use_allowed"] is False
