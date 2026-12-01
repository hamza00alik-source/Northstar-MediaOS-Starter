# Image provider evaluation — 1 December 2026

## Current decision

**No image provider is approved or enabled for production generation.** The first candidate is Cloudflare Workers AI with Black Forest Labs FLUX.1 [schnell]. The adapter is implemented behind local approval gates, but the provider remains blocked in the catalog.

## Candidate: Cloudflare Workers AI — FLUX.1 [schnell]

Evidence checked 1 December 2026:

- Cloudflare model documentation identifies the REST model ID as `@cf/black-forest-labs/flux-1-schnell` and documents a text-to-image response containing a base64 image.
- Cloudflare pricing lists FLUX.1 schnell at 9.60 Neurons per step ($0.0001056 per step), and a 10,000-Neuron daily free allocation for both Workers Free and Workers Paid.
- On Workers Free, usage beyond the free allocation fails; the account must upgrade to Workers Paid to use more. On Workers Paid, usage above the daily allocation is billed at $0.011 per 1,000 Neurons. The adapter therefore requires a confirmed Workers Free account and never attempts to upgrade or switch billing.
- Cloudflare's Workers AI data-usage documentation says standard inference inputs and outputs are not retained after processing, subject to stated exceptions, and are not used to train AI models. Stateful features, application logs, AI Gateway logging/caching and third-party services can have separate retention/processing behavior.
- Black Forest Labs' official FLUX repository identifies FLUX.1 [schnell] as Apache-2.0 and states it may be used commercially. This is a model-weight license, not a blanket guarantee about every hosted API's terms or every output.
- The account's current plan, applicable self-serve agreement, model availability, and all applicable acceptable-use restrictions still need to be checked in the actual account.

## References

- Cloudflare model docs: https://developers.cloudflare.com/workers-ai/models/flux-1-schnell/
- Cloudflare pricing and per-model neuron rates: https://developers.cloudflare.com/workers-ai/platform/pricing/
- Cloudflare Workers AI data usage: https://developers.cloudflare.com/workers-ai/platform/data-usage/
- Official FLUX model card: https://github.com/black-forest-labs/flux/blob/main/model_cards/FLUX.1-schnell.md
- Official FLUX repository/license: https://github.com/black-forest-labs/flux

## Why it is not enabled

1. No Cloudflare account, account ID or API token has been connected for this project.
2. Northstar has not verified the actual account is Workers Free.
3. Applicable hosted-service agreement and acceptable-use restrictions have not been reviewed against Northstar's intended commercial workflow.
4. The account must be checked to ensure it has not been upgraded or configured for paid billing. The adapter does not itself inspect account billing status.
5. Generated images must pass visual QA and asset-provenance registration before rendering.

## Enablement checklist

- [ ] Confirm the actual account is on Workers Free in the Cloudflare dashboard.
- [ ] Review the applicable Cloudflare self-serve agreement and Workers AI acceptable-use terms for the intended commercial use.
- [ ] Verify model availability and current model parameters.
- [ ] Test one low-risk sample only after explicit account/credential setup and user approval.
- [ ] Record model ID, generation timestamp, prompt, response metadata and source license.
- [ ] Verify output quality and ensure no unsupported product claims or fabricated packaging.
- [ ] Only then consider changing candidate status to approved. Any activation remains subject to a separate explicit approval.

## Alternatives

- Self-hosting FLUX.1 [schnell] is licensed under Apache-2.0, but requires substantial GPU compute and is not currently a zero-cost practical route on the user's Android-only setup.
- One-time trial credits and unmetered community endpoints are not treated as dependable production infrastructure.
