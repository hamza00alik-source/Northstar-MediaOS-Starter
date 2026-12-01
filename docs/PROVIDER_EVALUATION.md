# Image provider evaluation — 1 December 2026

## Current decision

**No image provider is approved or enabled for production generation.** The first candidate is Cloudflare Workers AI with Black Forest Labs FLUX.1 [schnell]. It is technically promising but remains blocked pending a full hosted-service terms and account-billing review.

## Candidate: Cloudflare Workers AI — FLUX.1 [schnell]

Evidence checked 1 December 2026:

- Cloudflare model documentation identifies the REST model ID as `@cf/black-forest-labs/flux-1-schnell` and documents a text-to-image response containing a base64 image.
- Cloudflare pricing documents 10,000 Neurons per day at no charge on Workers Free and Workers Paid. Workers Paid usage above the daily allocation is billable; therefore the free allowance alone does not guarantee a zero-cost account.
- Black Forest Labs' official FLUX repository identifies FLUX.1 [schnell] as Apache-2.0 and states it may be used commercially. This is a model-weight license, not a blanket guarantee about every hosted API's terms.
- Before enabling the hosted endpoint, Northstar must separately verify Cloudflare's applicable AI service terms, data handling, account plan, billing controls, quota exhaustion behavior, and any provider-specific restrictions.

References:
- Cloudflare model docs: https://developers.cloudflare.com/workers-ai/models/flux-1-schnell/
- Cloudflare pricing: https://developers.cloudflare.com/workers-ai/platform/pricing/
- Official FLUX model card: https://github.com/black-forest-labs/flux/blob/main/model_cards/FLUX.1-schnell.md
- Official FLUX repository/license: https://github.com/black-forest-labs/flux

## Why it is not enabled

1. No Cloudflare account, account ID or API token has been connected for this project.
2. Northstar has not verified that the account is on Workers Free rather than a billable plan.
3. The hosted service terms and commercial permissions have not been reviewed to completion.
4. Daily quota exhaustion and any billing fallback must be demonstrated to fail closed.
5. The generated images must pass visual QA and asset-provenance registration before rendering.

## Enablement checklist

- [ ] Confirm applicable Cloudflare Workers AI service terms allow Northstar's commercial use case.
- [ ] Confirm the account is on Workers Free and has no paid billing route that could incur charges.
- [ ] Verify exact model quota/Neuron consumption and hard-stop behavior.
- [ ] Test one low-risk sample after explicit account/credential setup and user approval.
- [ ] Record model ID, version/date, prompt, generation timestamp, response metadata and source license.
- [ ] Verify output quality and ensure no unsupported product claims or fabricated packaging.
- [ ] Only then change candidate status to approved and implement the production adapter.

## Alternatives

- Self-hosting FLUX.1 [schnell] is licensed under Apache-2.0, but requires substantial GPU compute and is not currently a zero-cost practical route on the user's Android-only setup.
- One-time trial credits and unmetered community endpoints are not treated as dependable production infrastructure.
