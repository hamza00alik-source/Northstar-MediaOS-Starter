from mediaos.provider_catalog import provider_catalog


def test_candidates_are_listed_but_all_remain_blocked():
    items = provider_catalog()
    assert {item["provider_id"] for item in items} == {
        "cloudflare-workers-ai-flux-schnell",
        "agnes-local-service",
    }
    assert all(item["enabled"] is False for item in items)
    assert all(item["generation_allowed"] is False for item in items)


def test_cloudflare_is_candidate_only_until_service_terms_are_verified():
    item = next(item for item in provider_catalog()
                if item["provider_id"] == "cloudflare-workers-ai-flux-schnell")
    assert item["availability"] == "candidate_blocked_pending_service_terms"
    assert item["terms_reviewed"] is False
    assert item["commercial_use_allowed"] is False


def test_agnes_is_adapter_only_until_terms_and_runtime_are_verified():
    item = next(item for item in provider_catalog()
                if item["provider_id"] == "agnes-local-service")
    assert item["availability"] == "adapter_only_blocked_pending_terms_and_local_service"
    assert item["terms_reviewed"] is False
    assert item["commercial_use_allowed"] is False
