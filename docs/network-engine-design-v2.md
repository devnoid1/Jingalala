# Jingalala Network Engine revised system design

**Revision 2 · 21 November 2026 · Planning only.** This revision supersedes the [original design](network-engine-design.md). Use the [revised feature status](network-engine-status-v2.md) for implementation progress. Inputs were PRD v1.1, the repository audit, the attached plan review, and the discussion about importing files larger than 2 MB. Priorities, pricing and limits below are design decisions or proposals, with open approvals called out. The review itself authorized no deployment or provider access.

## Product and release scope

**Find a warm path for a specific job and follow it through to an application.** A signed-in user starts from Jobs or Applications, sees people at the target employer with sourced relationship evidence, copies an editable introduction request, and records any real outcome on the application. Network also works as a private directory for direct search.

| Release | User outcome |
|---|---|
| **P0 pilot** | Private directory, browser-side CSV and LinkedIn ZIP import, resumable batches, preview and confirm, deduplication, evidence and freshness, company filtering, manual referral tracking on Applications, copy-only requests, and complete deletion. First-time users get a fictional preview, step-by-step export instructions, and a local “I requested my export” state. |
| **First follow-up** | A forwardable referral packet with a selected tailored résumé, job link, and editable three-line summary. Add verified application-linked Inbox reply suggestions, manual contacts/notes/tags, and additional import presets in separate slices. |
| **Later or gated** | Outlook or Gmail metadata sync after provider approval, X and Instagram access, an opt-in network signal on job cards, alerts, inferred former colleagues, consented sharing, and grounded AI drafts. |

P0 supports one direct introduction request to a known person. It can show that LinkedIn recorded a first-degree connection or that the user imported a contact. A two-hop path needs permission and evidence for both edges. The initial feature copies content and records user-confirmed actions. Every external send stays in the user’s mail or messaging app.

## Architecture and reuse

```mermaid
flowchart LR
    File["User-owned file"] --> Browser["Browser worker selects CSV and maps fields"]
    Browser --> Import["Authenticated import session and bounded batches"]
    Import --> Stage[("Private expiring staging")]
    Stage --> Merge["Confirm and resolve identities"]
    Merge --> DB[("Postgres private directory and evidence")]
    Job["Job or application"] --> Search["Company-scoped Network search"]
    DB --> Search
    Search --> Draft["Copy an introduction request"]
    Draft --> Manual["User records a real referral action"]
    Manual --> App["Application timeline and reminder"]
    Inbox["Later tagged Inbox replies"] -.-> App
```

- Add `src/jobify/network/` and a lazy `/app/network` page. Reuse the authenticated API service, dashboard controls, and current-user dependency. Register the router in both API entry points, register models, and use Alembic. The existing Vercel rewrite covers the route in code. Verify a signed-in refresh on staging.
- Keep Network people and evidence separate from legacy `Contact`, which allows nullable ownership, requires company, and is tied to outreach. Reuse the résumé importer’s archive safety tests and LinkedIn preamble examples. Write a dedicated connections parser.
- Reuse the copy/edit patterns from `JobOutreach.jsx` and `mailDraft.js`, existing application ownership and timeline conventions, and the Inbox’s application-tagged reply address for a later linking slice. Keep invite-friends and the send-capable founder composer separate.
- Reuse explainable ranking concepts from `src/contact_intelligence/`. Test its title taxonomy for later function and seniority filters. An organizational path establishes professional relevance only.
- The legacy X client’s shared default owner, mock tokens, write scopes and disk fallbacks rule it out as a production connector. Reuse DTO ideas for a future read-only adapter. Legacy Instagram profiles are fictional. The LinkedIn discovery/enrichment client does not establish private connections. No legacy profile or token caches seed Network.

## Import more than 2 MB

Retain the app’s **2 MB per-request limit** and support a larger total import over multiple requests. The full ZIP stays on the device. Vercel defaults to 4.5 MB per request. Its 20 MiB beta requires Performance memory on Pro or Enterprise, so the design has no hosting upgrade dependency. [Vercel function limits](https://vercel.com/docs/functions/limitations)

1. **Read locally in a worker.** Open CSV directly or extract exactly one eligible regular `Connections.csv` member in the browser. Bound ZIP size, directory entries, declared and actual expansion, and maximum row and field lengths. Reject corrupt, encrypted, ambiguous, or oversized archives with a clear way to retry via an extracted CSV. Start with ZIP/CSV and benchmark on mobile. Never upload other ZIP members or a raw archive.
2. **Map and review.** Display headers and a small sample before uploading. Map by column index with LinkedIn header/preamble handling, quoted commas and newlines, and Unicode. Preview uses columns the user approved. A new mapping creates a new session. Retain selected files in browser memory while the page is open. To resume after reload, the user reselects the same file and the browser verifies it matches the session.
3. **Stage validated batches.** An authenticated import session binds the provider, normalized mapping, owner and expiry. Transmit complete parsed records in deterministic order. Target **at most 1 MiB of serialized payload per batch**, with an absolute 2 MB request guard. Cap bytes, contacts, concurrent sessions and preview rate per user. The API treats browser-parsed rows as untrusted and validates every allowed field. A batch index plus server-computed content digest makes replay idempotent and a conflicting replacement an error. Return received batch indexes so retry resumes cleanly.
4. **Preview against the directory before commit.** Stage only mapped data under a short expiry. Validate expected batch count, contiguous indexes, row totals and source consistency before producing a server-authoritative summary. Detect duplicates across all batches, conflicts with the current directory and invalid rows. Confirm once against that reviewed result. A changed mapping, expired session or materially changed identity decision requires a new preview.
5. **Commit atomically.** Small imports may commit synchronously. Queue large imports on the existing worker with idempotent scheduling and a recovery path for failed dispatch. A per-user transaction lock serializes identity changes. The directory sees all committed results at once. Bind commits to a valid session and current directory generation so retries, worker races, and deletions cannot recreate removed contacts. Repeating confirmation returns the original result. Keep created, matched/duplicate, skipped and invalid counts that sum to rows seen. Clean up staged records on commit, cancel, expiry and account deletion. Export validation reports with row numbers and fixed reasons only.

Expired sessions are rejected on access. Run `python -m src.jobify.network.expire_imports` periodically to purge idle expired sessions and their batches. Cancellation and directory deletion cascade immediately.

The target is **30,000 contacts in one import**, measured with realistic synthetic name lengths, optional fields, multibyte characters and many quoted records. Test mid-upload disconnect, same-batch replay, changes on reselect, concurrent confirm, worker retry and deletion during processing. Start with explicit per-session total byte and row budgets, tune them using staging memory and database measurements, and publish only the tested capacity. A single oversized row must fail clearly.

## People, companies and evidence

| Model | Purpose and invariants |
|---|---|
| `network_people` and `network_identities` | Private searchable projection plus evidence-backed key claims. Multiple observations can support the same exact key. The resolver must reject conflicting assignments within a tenant rather than silently pick a person. Match on canonical LinkedIn profile URL, provider-stable ID or an exact verified email. Exported emails are unverified observations. Name, employer and mutable handle alone never merge people. |
| `network_sources` and `network_evidence` | Tenant-owned source instances and attributable observations. Store field, value and provenance for each useful observation. Show the date of the export when known, or “Imported on” when it is unknown. A LinkedIn connection date says when the people connected. It says nothing about when a title or company changed. |
| `network_import_sessions`, batches and reports | Tenant-bound staging, expiry, idempotency and outcome counts. Store only needed mapped data, with a purgeable lifecycle. Remove raw file names and archive contents from server data and logs. |
| Company directory and aliases | Use curated company aliases, trusted domains present in source job data, and user-confirmed tenant-only overrides. Keep a source and reason for each alias. Distinct regional entities or subsidiaries can remain separate. Manual corrections are reversible and make no global changes. |
| `application_referral_events` | A private, append-only application stream with user-confirmed `requested`, `replied` and `referred` actions, timestamps, and an optional person reference. Changes affect referral progress only. They do not change the application’s own stage. |

Use tenant-first queries and stable pagination for name, title, company, and source. Prioritize text relevance and present explicit relationship reasons and supporting dates. The result row shows field provenance and freshness when available. On deletion, remove source observations and rebuild materialized fields and identity links from surviving evidence. Verify tenant constraints and the existing account purge’s handling of FK columns before introducing composite ownership FKs. Add a regression test for a user ID colliding numerically with another tenant’s record ID.

## Referral workflow

1. **Find people for a job.** Jobs and Applications open Network with a validated job/company context and, where available, the user-owned application ID. Authorize ownership on the API before any application read or write. Search with normalized names and trusted aliases. Show the source of each company match.
2. **Copy a request.** Generate a plain, editable template from user-visible facts. Copying leaves the referral status untouched. A user without an application can still copy a request and explicitly link it later.
3. **Record the outcome.** On the application, the user marks “Referral requested,” “Replied,” or “Referred.” Repeated clicks are idempotent. Preserve timestamps and corrections in the application’s referral events. Show an in-app reminder after approximately seven days for a request with no recorded response. Let the user dismiss it or mark an outcome. The reminder sends no external message.
4. **Follow-up.** The referral packet combines one user-approved résumé version, the posting link and a fact-grounded summary. Keep sharing explicit and user-controlled. When the Inbox slice ships, use the existing application-tagged reply address and thread evidence only when correlation is unambiguous. Offer a review action for uncertain replies. A reply alone cannot prove a referral.

Later warm-path scoring should be a separately labelled badge or sort option showing known people at the employer. The job’s résumé fit score continues to mean fit. Alerts, possible former colleagues, and shared-network search require separate preferences and evidence rules.

## API shape and controls

All routes below use `/api/me/network`, existing current-user authentication, standard error envelopes and `Cache-Control: no-store` for personal data. Application referral routes use the existing application service and ownership checks.

| API | Contract |
|---|---|
| `GET /imports`, `POST /imports`, `GET /imports/{id}` | Read the owner's next generation and active session ID, create a session, or inspect its upload progress. |
| Session manifest | One session per owner expires after one hour. On an explicit new import, read the current generation and include it in the create request. Keep that generation on every retry. The first successful create consumes it atomically. The same generation and manifest can resume only the active session. After cancellation, expiry or directory invalidation, a stale create returns 409. Older clients that omit the generation use zero. |
| `PUT /imports/{id}/batches/{index}` | Send a JSON object with a rows array. Each row contains exactly the mapped fields as strings. Local limits are 1 MiB per request, 1,000 rows per batch, 512 batches and 32 MiB of canonical mapped JSON per session. Zero-based indexes may arrive out of order. Identical retries succeed, conflicting retries return 409. Create, inspect and upload return receivedBatchIndexes, receivedRows and receivedBytes. |
| `POST /imports/{id}/preview`, `POST /imports/{id}/commit`, `DELETE /imports/{id}` | Final authoritative preview, confirmed enqueue/commit, and safe cancellation or cleanup. A confirmation carries the applicable preview/version. |
| `GET /contacts`, `GET /contacts/{id}`, `GET /companies`, `GET /sources` | Scoped, paginated search. Explain identity/company matches and provide freshness and truthful source status. |
| `DELETE /contacts/{id}`, `DELETE /sources/{id}`, `DELETE /` | Drop scoped data, recompute surviving projections, invalidate stale work, and clear caches. |
| `GET/POST /api/applications/{id}/referrals` | Read the referral timeline. Explicitly add or correct a user-confirmed action using an idempotency key. |

Before pilot, approve privacy/terms language for imported third-party data, account/subscription lapse retention, source deletion and backup expiry. Verify database and backup encryption at rest. Token secrets remain separately encrypted server-side. Decide whether searchable PII needs field-level encryption beyond storage encryption based on the approved threat model and search tradeoffs. Keep private contacts out of model training, cross-user matching and analytics. Set per-user contact/import allowances, throttle preview/session creation, and prohibit purchased or scraped contact lists in the product terms. Expose “What we store” and a prominent delete control.

## Providers, libraries and measurement

| Area | Choice |
|---|---|
| Browser import | Spike `@zip.js/zip.js` for bounded per-member streaming and worker support, plus Papa Parse for local CSV with quoted records. Load both only on the import screen. Confirm worker/CSP behavior, Safari and low-memory mobile behavior with representative files. Keep server-side schema/limit validation authoritative. [zip.js](https://gildas-lormeau.github.io/zip.js/) · [Papa Parse](https://www.papaparse.com/docs) |
| API and worker | Reuse FastAPI/Pydantic, SQLAlchemy/Postgres, Alembic and the existing Celery/Redis stack. Use SQL and tenant-first indexes before adopting `pg_trgm` for measured search problems. |
| Quality | Use pytest for API/integration, Hypothesis for normalization and replay properties, and Playwright for import through referral tracking on desktop and mobile. Add Postgres race and purge tests. Use synthetic fixtures to keep private data out of CI. |
| LinkedIn, Google Contacts, Outlook CSV, vCard | LinkedIn exports and generic CSV are P0. Add specific Google Contacts CSV and Outlook CSV presets using real format fixtures after P0. Evaluate a maintained vCard parser only after testing source samples. [LinkedIn export](https://www.linkedin.com/help/linkedin/answer/a566336) |
| Outlook and Gmail | The first connector is whichever can ship with verified permissions, sandbox data and cost, with Outlook currently the candidate. Use delegated `Mail.ReadBasic` plus MSAL/HTTPX for Outlook. Gmail’s existing send grant cannot read metadata, and Google classifies `gmail.metadata` as restricted. No message bodies or attachments are needed. [Microsoft Graph permissions](https://learn.microsoft.com/en-us/graph/permissions-reference#mailreadbasic) · [Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes) |
| X and Instagram | Keep off until official entitlement, scopes, costs, fields and supported regions are confirmed. Keep legacy automated engagement and fabricated profiles outside Network. [X Following API](https://docs.x.com/x-api/users/get-following) · [Meta Data Portability](https://developers.facebook.com/docs/data-portability/) |
| Pricing | Proposed: zero credits for import, search, manual referral tracking, copy-only templates and deletion within existing account access. Do not change subscription access in P0. AI drafts and any credit price remain a future product decision. |

Track aggregate and opt-out-aware events for import completion (confirmed commits divided by started eligible imports), search use per active Network user, drafts copied, and application referral requests that later reach Interview. Choose a cohort and observation window before drawing conclusions. Referral outcomes are signals of usage, with no causal attribution claim. Send no contact names, addresses, job/application IDs, search terms, draft text or file metadata to analytics. Compute referral-to-interview aggregates server-side with a minimum reporting cohort.

## Pilot delivery order

| Order | Build slice | Definition of done |
|---|---|---|
| 1 | Tenant foundation and deletion | Migration, user ownership, purge and account-delete tests pass on Postgres. Endpoints and flag are wired into the customer API. |
| 2 | Import spike and protocol | Browser extract/mapping with bounded batches, resume, expiry, 30,000-contact staging benchmark and queue thresholds measured. No original archive leaves device. |
| 3 | Identity and directory | Import, confirm, safe summary, searchable contacts, company aliases and freshness. Keyboard/mobile acceptance and cross-tenant tests pass. |
| 4 | Application loop | Contextual search, copy, explicit referral outcomes and in-app reminder. Application stage and unrelated credits stay unchanged. |
| 5 | Pilot readiness | Simple cold-start flow, privacy/retention sign-off, opted-out analytics check, migration rehearsal, production API/frontend alignment, staged data cleanup and signed-in smoke tests. |

Use the PRD’s 12 hours as a spike or limited slice timebox, with **at least two hours reserved for verification and rollback rehearsal**. The expanded P0 needs re-estimation after the import spike. If time is tight, defer automatic reply matching, AI, additional presets and advanced UX. Keep deletion and tenant isolation as release gates. Launch behind server-side flags, apply additive migrations first, deploy compatible API/frontend builds, verify with a synthetic account, then enable the pilot. Roll back via flags and application versions while preserving imported data.
