"""Evidence-based provider shortlist. Candidates are not automatically enabled."""
from dataclasses import asdict
from mediaos.providers import CostClass, ProviderDescriptor


CANDIDATES = [
    ProviderDescriptor(
        provider_id="agnes-local-service",
        media_type="video",
        availability="adapter_only_blocked_pending_terms_and_local_service",
        cost=CostClass.UNKNOWN,
        terms_reviewed=False,
        commercial_use_allowed=False,
        notes=(
            "Tested local HTTP adapter for Agnes Video Generator. Agnes runs separately on "
            "loopback and manages its own upstream API key. No live tasks are submitted by "
            "MediaOS; end-to-end orchestration is not yet connected."
        ),
    ),
    ProviderDescriptor(
        provider_id="cloudflare-workers-ai-flux-schnell",
        media_type="image",
        availability="candidate_blocked_pending_service_terms",
        cost=CostClass.FREE,
        terms_reviewed=False,
        commercial_use_allowed=False,
        notes=(
            "Cloudflare documents a 10,000-Neuron daily free allocation, but usage above "
            "that allowance is billable on Workers Paid. FLUX.1 schnell model weights are "
            "Apache-2.0; hosted-service terms, free-plan account status and quota enforcement "
            "must be verified before commercial generation."
        ),
    )
]


def provider_catalog() -> list[dict]:
    """Return candidate metadata without presenting candidates as enabled providers."""
    return [
        {
            **asdict(item),
            "cost": item.cost.value,
            "enabled": False,
            "generation_allowed": False,
        }
        for item in CANDIDATES
    ]
