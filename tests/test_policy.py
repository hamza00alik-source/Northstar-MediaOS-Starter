import pytest

from mediaos.providers import (
    CostClass,
    ProviderBlocked,
    ProviderPolicy,
    assert_provider_allowed,
)


def test_unknown_cost_is_blocked_without_approval():
    policy = ProviderPolicy(CostClass.UNKNOWN, True, True, False)
    with pytest.raises(ProviderBlocked):
        assert_provider_allowed(policy)


def test_unreviewed_terms_are_blocked():
    policy = ProviderPolicy(CostClass.FREE, False, True, False)
    with pytest.raises(ProviderBlocked):
        assert_provider_allowed(policy)


def test_commercial_use_must_be_confirmed():
    policy = ProviderPolicy(CostClass.FREE, True, False, False)
    with pytest.raises(ProviderBlocked):
        assert_provider_allowed(policy)


def test_reviewed_free_provider_passes():
    policy = ProviderPolicy(CostClass.FREE, True, True, False)
    assert_provider_allowed(policy)
