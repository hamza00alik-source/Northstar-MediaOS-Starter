# Cloudflare image adapter — guarded implementation

The code adapter exists for integration testing, but it is **not enabled** and is not exposed through the FastAPI routes.

## Required local gates

The adapter refuses to make a network request unless all of these environment variables are set:

- `CLOUDFLARE_ACCOUNT_ID`
- `CLOUDFLARE_API_TOKEN`
- `MEDIAOS_CLOUDFLARE_PROVIDER_ENABLED=true`
- `MEDIAOS_CLOUDFLARE_FREE_PLAN_CONFIRMED=true`
- `MEDIAOS_CLOUDFLARE_TERMS_APPROVED=true`
- `MEDIAOS_CLOUDFLARE_USER_APPROVED=true`

These are deliberate, independent gates. Do not put credentials in GitHub source files, commit history, screenshots, or logs. Use a local secret manager/environment configuration only after the account owner has approved setup.

## Safety boundary

- No credentials or account have been connected by this change.
- No live inference request was made; tests use a mocked HTTP response.
- The adapter is not wired into a public endpoint or automatic production workflow.
- The catalog continues to report the candidate as disabled and generation as disallowed.
- The free-plan flag must only be set after checking the actual Cloudflare account dashboard. A Workers Paid account may incur overage charges.
- The adapter does not perform automatic retries or provider failover.
- The adapter stores returned image bytes in process memory only; durable asset registration and provenance remain separate workflow steps.

## Important limitation

A local environment flag is an operator assertion, not independent proof of the account's billing plan. Before any real use, confirm the plan and current Workers AI terms in the Cloudflare dashboard and documentation, then obtain explicit user approval. If the account is not Workers Free, leave this integration disabled.

## Tests

The tests verify request construction and that missing approval gates block before any network call. They do not verify live provider availability, generated-image quality, quota consumption, or commercial rights of a particular output.
