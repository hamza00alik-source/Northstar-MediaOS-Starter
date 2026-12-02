# Northstar BusinessOS and full-company AI blueprint

## Product definition

Northstar is an independent AI media and technology company. It is not limited
to image or video generation. Its product architecture has three layers:

1. **Northstar MediaOS** — production control plane for briefs, product facts,
   campaigns, stories, images, video, audio, rendering, quality checks,
   approvals, distribution preparation and analytics.
2. **Northstar BusinessOS** — company operations plane for CRM, sales pipeline,
   customer records, tasks, proposals, quotation/invoice drafts, support,
   delivery tracking, finance visibility and management reporting.
3. **Northstar Research** — model and data research plane for evaluation,
   training, fine-tuning, model registry, dataset governance and deployment
   gates. Northstar Mind is one experimental text model in this plane, not the
   entire company intelligence.

## Target agent organisation

| Agent / role | Responsibilities | Authority |
|---|---|---|
| Executive Orchestrator | Understand goals, delegate, monitor work, prepare decisions | Cannot override approval gates |
| Research Analyst | Market, competitor, customer and product research | Research and draft only |
| Sales / CRM Agent | Lead intake, qualification, pipeline, follow-ups and proposals | Draft; sending requires approval |
| Account Manager | Customer requirements, status, delivery and support | Routine internal updates |
| Media Strategist | Campaigns, positioning, content calendars and story angles | Draft and plan |
| Creative Producer | Scripts, storyboards, image/video production jobs | Run only approved/free or authorised providers |
| QA / Rights Agent | Factual, technical, brand, safety, provenance and licence checks | Can block work; cannot self-approve exceptions |
| Operations Agent | Tasks, deadlines, supplier/delivery workflow and handoffs | Internal actions within policy |
| Finance Analyst | Quote/invoice drafts, cost/revenue tracking and forecasts | Read/analyse/draft; no money movement |
| Customer Support Agent | Classify enquiries, prepare answers and track resolution | Draft; external replies need approval |
| Model Research Agent | Benchmark, train, evaluate and register proprietary models | Isolated research; no production promotion without gates |

These are logical responsibilities, not claims that separate autonomous AI
models already exist. They can initially be deterministic services and
workflow modules, later delegated to specialised models/agents as evidence
justifies.

## Business capabilities

- CRM: leads, customers, contact history, qualification, stage transitions.
- Sales: needs discovery, opportunity tracking, proposals and quote drafts.
- Delivery: tasks, owners, deadlines, production jobs, supplier/customer
  milestones and blockers.
- Media: campaigns, stories, asset creation, video assembly and QA.
- Finance: draft quotations/invoices, expense and revenue records, margin
  analysis and forecasts.
- Support: customer requests, issue classification, response drafts and
  resolution tracking.
- Intelligence: company knowledge, search/retrieval, reporting and
  evidence-backed recommendations.
- Governance: permissions, audit events, provenance, approvals and model
  promotion controls.

## Current implementation boundary (2026-12-02)

Implemented in the repository:
- SQLite persistence and FastAPI control plane.
- MediaOS products, campaigns, story drafting, production jobs, assets,
  approvals, provider policy, local rendering and media workflow scaffolding.
- Northstar Mind v0.1 experimental byte-level Transformer and CPU benchmark
  pipeline. Generation quality is currently inadequate for production.
- BusinessOS first slice: customers, leads, lead-stage transitions, conversion
  of won leads to customers, internal tasks, quotation drafts, invoice drafts
  and audit events.

Not implemented or not yet verified:
- A capable general-purpose Northstar foundation model.
- A reliable autonomous executive agent or multi-agent reasoning system.
- Live email/WhatsApp sending, external CRM synchronisation or autonomous
  customer communication.
- Accounting ledger, tax compliance, payment processing, banking or money
  movement.
- Verified supplier procurement, logistics integrations or contract execution.
- Production-grade authentication, role-based access control, tenant isolation,
  hosted deployment, backups and monitoring.
- A fully verified real AI image/video/audio production pipeline and
  commercial usage rights for every provider/output.

## Autonomy and approval policy

Can be automated within the local system:
- Research and analysis, classification, summarisation and internal reports.
- Lead scoring suggestions, CRM updates, task creation and reminders.
- Drafting customer replies, proposals, scripts, quotes and invoices.
- Media preparation and quality checks using explicitly permitted providers.
- Internal workflow orchestration, retries and audit logging.

Must remain human-approved:
- Sending external messages or publishing content.
- Issuing quotations/invoices as binding commercial documents.
- Accepting contracts, orders, supplier commitments or legal terms.
- Spending money, paid APIs, subscriptions, hosting or GPU usage.
- Payments, refunds, bank transfers, credit and financial account changes.
- Sharing credentials, confidential data or granting access.
- Training on new sources unless rights and explicit approval are recorded.

## Technical architecture

- **Control plane:** FastAPI, SQLite for local prototype, durable job/task/event
  records, explicit workflow states.
- **Knowledge plane:** verified company/customer/product facts with source,
  timestamp, confidence and permission metadata; retrieval before generation.
- **Agent plane:** role-scoped tools, typed inputs/outputs, bounded retries,
  task delegation, event trail and policy enforcement.
- **Model plane:** model registry and replaceable adapters; deterministic
  business rules remain outside language models.
- **Media plane:** provider adapters, asset store, rendering, QA and provenance.
- **Security plane:** authentication, RBAC, secrets management, tenant
  boundaries, audit retention and approval enforcement before any external
  side effect.

## Roadmap

1. **BusinessOS core (now):** CRM, pipeline, tasks, quote/invoice drafts,
   audit events and API tests.
2. **Business workflows:** opportunities, activity timeline, support tickets,
   product/service catalogue, delivery tracking and reporting.
3. **Knowledge and intelligence:** company knowledge base, source-linked
   retrieval, deterministic lead scoring and business dashboards.
4. **Agent orchestration:** role-scoped agents operating only through typed
   tools, approval queues and event-driven workflows.
5. **Integrations:** email/calendar/CRM/accounting/provider connectors only
   after permission and security review; sending and financial actions remain
   approval-gated.
6. **Northstar models:** improve text, image, audio and video capabilities
   separately; evaluate against external and statistical baselines. Do not
   label a model general-purpose until it passes broad, reproducible tests.
7. **Production deployment:** authentication, RBAC, tenant isolation, secure
   hosting, backups, monitoring and recovery before handling real customer
   business data.

## Definition of a full business-capable Northstar

Northstar qualifies only when it can reliably understand a business objective,
retrieve verified company context, plan and delegate work, execute authorised
internal operations, prepare customer-facing outputs, measure results, recover
from failures, and provide a complete audit trail—while correctly stopping for
human approval on consequential external actions.

A collection of media generators alone does not meet this definition.
