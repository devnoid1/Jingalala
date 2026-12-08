# Jingalala Network Engine system design

**Archived draft.** Use the [revised system design](network-engine-design-v2.md) for implementation.

**Decision draft · 21 November 2026 · PRD v1.1.** The audit covers repository tree `01b0b9d1`, identical to merged `18ebd954` at review, and the `refactor/legacy-quarantine` snapshot for relevant modules. See the [feature status and acceptance checks](network-engine-status.md). The attached PRD supplies requirements and proposals. Repository code and provider documentation establish what is available.

## First release

Build a private directory for signed-in users. Import a user-owned CSV or LinkedIn connections export, validate the mapping in a preview, confirm the import, search contacts, inspect evidence, and copy an editable introduction request. Ship deletion of a person, a source, and the entire directory with the first release. Keep the invite-friends program, applications, and founder outreach separate.

The directory can answer **“Who do I know at Google?”** with observed, source-labelled connections. An actual two-hop introduction requires permission and evidence for both edges. **“Who have I emailed recently?”** requires a permitted Outlook metadata sync. A name in a CSV alone gets an unknown relationship label. Take the PRD’s 12 hours as an initial timebox. The release gate is successful isolation, import, deletion, and staging verification.

## Legacy reuse

| Existing code | Finding | Network decision |
|---|---|---|
| `src/jobify/resume/linkedin_import.py` and `tests/test_linkedin_import.py` | Bounded ZIP reads and LinkedIn CSV preamble handling. The known-member list is for résumés and excludes connections. | Reuse defensive patterns and fixtures. Write a dedicated `Connections.csv` parser. Preserve quoted multiline records, reject ambiguous headers, and report limits visibly. |
| `src/referral/linkedin_client.py` and legacy extension | The client does third-party company/profile discovery with disk and sample fallback. It does not read a member’s private connections. | Keep enrichment, cached profiles and extension automation outside Network. Use user-owned exports. |
| `src/x_referral/{auth,client,service}.py` and `src/core/models/legacy.py::XOAuthToken` | PKCE and profile DTO patterns exist. The current and legacy X auth paths have in-memory state, test token fallbacks, shared default ownership, and write scopes. The client includes disk/sample fallbacks and engagement actions. | Reuse DTO ideas and clearly typed errors. Build a narrow read-only connector after entitlement is confirmed. Keep old tokens, caches, and engagement code outside this boundary. |
| `src/instagram_referral/service.py` | Search constructs sample profiles. It also produces DM copy. | Reuse the idea of an editable template and use explicitly fictional demo data. There is no relationship connector to migrate. |
| `src/contact_intelligence/` | Role hierarchy and PageRank model professional relevance and decision-maker reachability. | Reuse explainability patterns. Start with attributed evidence and deterministic sorting. Company hierarchy supplies no personal relationship evidence. |
| `src/core/models/applications.py::Contact` | Legacy outreach contact has nullable ownership, mandatory company, one source label, and outreach-record links. | Use dedicated Network tables with required ownership and evidence. Leave the legacy CRM and public founder catalog separate. Consider deliberate stable-ID links later. |
| `src/api/{deps,contract,customer_app}.py` and model registry | Verified user dependency, pagination, common errors, scoped queries, and production customer-router wiring exist. | Reuse directly. Register the router in both app entry points, and test production-app route parity. |
| `src/jobify/mail/gmail_sync.py` and `gmail_send.py` | Existing encrypted token and account status patterns. Mail parsing and sending have different scope. | Reuse encryption and test patterns, with a separate OAuth grant and one-time state for each future Network provider. |
| `jobify/src/app/{DashboardLayout,ui,JobOutreach}.jsx` and `jobify/src/lib/{apiClient,mailDraft}.js` | Shared UI, an editable draft/clipboard pattern, and authenticated API service seam. | Reuse accessible controls and service client. Build a copy-only draft panel. Keep the send-capable founder composer on its current screens. |

## Architecture

```mermaid
flowchart LR
    User["Signed-in user"] --> UI["Network page and service"]
    UI --> API["FastAPI with user-scoped queries"]
    API --> Import["Validate file and confirm import"]
    API --> Query["Search and inspect evidence"]
    API --> Delete["Delete person source or directory"]
    Import --> Resolve["Resolve identities and field provenance"]
    Delete --> Resolve
    Resolve --> DB[("Postgres people sources evidence imports")]
    Query --> DB
    Query --> Draft["Copy an editable introduction request"]
    Worker["Later approved metadata sync"] -.-> Resolve
```

Use `src/jobify/network/` for the router, schemas, parser, identity resolution and service. Register `src/core/models/network.py` and create the next Alembic revision. Local head at review was `a3d5f7b9c1e2`. Add a lazy `/app/network` page and authenticated service in `jobify/src/services/`. The existing Vercel wildcard rewrite covers the path in code. Deep-link and refresh testing are release checks. A public demo, if built, uses fixture-only data and disables account actions and uploads.

### Data model and privacy

| Table | Purpose and invariants |
|---|---|
| `network_people` | User-owned searchable projection with stable person ID, name, optional company/title/profile fields and references to supporting observations. |
| `network_identities` | Trusted key scoped to `(user_id, kind, normalized_value)`, with evidence that supports the association. |
| `network_sources` | Scoped import group or, later, authorized provider account. Future OAuth state stores provider account ID, granted scopes, encrypted token/cache, expiry, sync cursor and last successful sync. File sources have no credentials. |
| `network_evidence` | Owning user, source, person, stable source key, evidence type, observed fields, observation time if known, and import time. Keep connection date, last interaction and import date distinct. |
| `network_imports` | Preview ticket and commit result. Store scoped digest, provider, mapping, parser version, expiry, and aggregate result codes. Keep original file bytes and filenames out of durable data. |

Every read, update and delete must include the verified user’s ID. Require non-null ownership in the database, with tenant constraints on joins. Audit the existing account purge before adding composite FKs. It currently walks individual columns and selects the parent’s first primary key column. Update it to check actual referenced columns if needed, and test that deleting a user cannot remove another tenant’s rows when a user ID happens to match a person ID.

Delete evidence, identity keys, and source credentials in scope. Recompute the projection from surviving evidence. If deletion removes the only trusted link between identities, separate unsupported links. Delete orphaned people. Invalidate outstanding previews when relevant records are deleted. Prevent late sync from reviving deleted sources with a source generation check. Clear client cache on delete and account change. Future reimports may restore a deleted person and the UI should say so. Keep private responses `Cache-Control: no-store`. Exclude names, emails, file contents, filenames, queries, URLs, and tokens from telemetry and logs.

### Preview and confirm an import

1. Accept generic CSV or a LinkedIn ZIP containing exactly one supported `Connections.csv`. Start with a **1.9 MB file cap** under the app’s default **2 MB request cap**, enforced by `src/api/hardening.py`. Proposed initial limits are 256 ZIP entries, 5 MB of expanded content for the accepted member, and 10,000 rows. Also cap columns and field sizes. Validate limits by testing them on staging. For larger archives ask the user to extract and upload Connections.csv. Never extract files to the server filesystem or read unrelated archive members. [Vercel function limits](https://vercel.com/docs/functions/limitations)
2. Map name (or first and last name), email, company, title, profile URL, X handle and Instagram handle. Require a usable name and leave other absent fields blank. Accept Unicode, BOMs and quoted CSV fields. Validate allowed HTTPS profile hosts without fetching imported URLs. Reject corrupt files, unexpected encodings, duplicate headers and nested or ambiguous archives explicitly.
3. Return suggested mapping, bounded samples and validation outcomes. Mark contradictions for review; skip unresolved rows by default. Generate an expiring user-bound preview ticket for the file digest, provider, mapping and parser version. Mapping edits issue a fresh preview.
4. Commit only on explicit confirmation and re-upload of the same file. Revalidate under a per-user transaction lock, reject changed identity decisions that require a new preview, and record one result per ticket. Repeated successful requests return that result. Deleted or stale tickets cannot restore a removed directory.
5. Report created, matched/duplicate, skipped and invalid rows. These categories must add up to rows seen. Download a safe report containing row number, column code and fixed error reason. If a future report includes user cells, neutralize formula prefixes and test spreadsheet behavior.

### Identity resolution and queries

Match canonical LinkedIn profile URL, stable provider ID or an exact verified email. Evaluate all strong keys for contradictions before resolving a person. Generic CSV and LinkedIn export email cells are unverified. Treat them as observations unless explicitly reviewed. Never merge by name, company or handle alone. Keep multiple evidence records with dates, retain useful values when new sources omit them, and expose conflicting or stale fields in the person detail.

Use tenant-first indexes and the existing paginated response contract. Search normalized name, company, and title with an exact source filter. Rank exact matches first, then explicit relationship evidence and recorded recency, with a deterministic tie-breaker. Give each result an attributable reason instead of a closeness score. Measure before adding `pg_trgm` fuzzy search. Fuzzy matching may suggest manual review. It cannot authorize an automatic identity merge. [PostgreSQL pg_trgm](https://www.postgresql.org/docs/current/pgtrgm.html)

Add “Find people at this company” from Jobs and “Search my network” from Applications. Pass an encoded company filter normalized like the imported value. The link changes no application status and invokes no founder unlock. Use a plain, editable referral template with only the fields shown to the user. Avoid claiming a relationship where the evidence is unknown.

### API contracts

All paths shown are under `/api/me/network` and use the existing verified current user. Another user’s ID must behave like an absent record. Use standard error responses for unavailable sources, invalid mappings, stale previews and exceeded limits.

| Method and path | Contract |
|---|---|
| `POST /imports/preview` and `POST /imports/commit` | Multipart file plus mapping, then same file plus confirmed user-bound preview ticket. Commit is idempotent. |
| `GET /contacts` and `GET /contacts/{id}` | Paginated directory and filters. Detail includes validated links, evidence and field freshness. |
| `GET /companies`, `GET /sources`, `GET /imports` | Scoped facets, truthful source/connector state, and paginated history. |
| `DELETE /contacts/{id}`, `DELETE /sources/{id}`, `DELETE /` | Explicit UI confirmation. Scope and transactionally clear data, recompute remaining fields, and invalidate applicable previews. |
| Later `POST /outlook/connect`, `POST /outlook/sync`, signed provider callback | Preserve a separate provider flag. Browser receives consent redirect and status, with tokens encrypted server-side. |

## Provider and library choices

| Provider | Gate and fallback |
|---|---|
| LinkedIn | Ship user-owned export import. LinkedIn documents withheld export emails and approval restrictions for the consenting member’s first-degree connections API. [Export help](https://www.linkedin.com/help/linkedin/answer/a566336) · [Connections API](https://learn.microsoft.com/en-us/linkedin/shared/integrations/people/connections-api) |
| Outlook | Use Microsoft Entra delegated `Mail.ReadBasic` if app, redirect and consent are ready. Test the exact returned fields in a sandbox mailbox. Use a bounded recent window and allowlisted pagination. Store direction, participants, interaction count and dates. Keep message bodies, subjects and attachments outside sync. Verify local cleanup and document provider revocation behavior. [Graph list messages](https://learn.microsoft.com/en-us/graph/api/user-list-messages?view=graph-rest-1.0) · [Permissions](https://learn.microsoft.com/en-us/graph/permissions-reference#mailreadbasic) |
| X | The official Following API exists. Confirm the app’s endpoint access, scopes, fees and caps in its developer console before building. Store stable IDs and explicitly directional edges with cursor/backoff. Keep disabled or file-only until verified. [X Following API](https://docs.x.com/x-api/users/get-following) |
| Instagram | Happenstance reports an official Meta transfer. Jingalala’s eligibility, region and exact export/transfer schema remain unverified. Meta’s documentation was rate-limited during review. Keep the connector unavailable until entitlement and fields are established. [Happenstance Instagram](https://happenstance.ai/for/instagram) · [Meta Data Portability](https://developers.facebook.com/docs/data-portability/) |

For future OAuth, bind expiring one-time state and PKCE to the initiating user, provider, session and exact redirect. Encrypt tokens with existing server-side key management. Scope sync and limits per account. Honor `Retry-After`. Use an explicit consent model for shared directories and test immediate revocation before exposing any two-hop paths.

| Library | Decision |
|---|---|
| Python `csv`, `zipfile`, `io`, `hashlib`, `unicodedata` and `urllib.parse` | P0 parsing, bounded archive reading, file digest, normalization and validated links. Small dependency footprint and one source of parser truth. |
| Existing FastAPI, Pydantic, `python-multipart`, SQLAlchemy and Alembic | Reuse schema validation, uploads, transactions, and migrations. Evaluate a dedicated email syntax validator only if the existing constraints are insufficient. Keep DNS/deliverability probes out of import. |
| Existing React Router, dashboard components and native form controls | Shared navigation, mapping, evidence drawers and accessible dialogs. Use paginated lists first. Add virtualization only if profiling shows the need. |
| Existing pytest, Hypothesis and Playwright | Property-test parsers and dedupe invariants. Run tenant isolation on PostgreSQL. Browser-test mapping, notices, responsive controls, keyboard paths, copying and deletion with synthetic data. |
| MSAL Python and existing `httpx`, then Celery/Redis if needed | Add MSAL only for approved Outlook OAuth. Use `httpx` for narrowly scoped Graph requests and add worker orchestration for sync. [MSAL auth-code APIs](https://learn.microsoft.com/en-us/azure/active-directory/develop/migrate-python-adal-msal) |
| PostgreSQL `pg_trgm` and optional fuzzy-match libraries | Keep optional until slow searches or review workloads are measured. No separate vector search, graph database or LLM dependency for P0. |

## Feature by feature implementation

| Slice | Exit check |
|---|---|
| 1. Private foundation | Feature flag off by default. Tables, migration, router wiring and account purge test pass for two unrelated users in PostgreSQL. |
| 2. Import and provenance | CSV and LinkedIn fixtures produce the same preview and commit results. Replays, malformed archives, ambiguous identities and concurrent confirmation pass. |
| 3. Usable directory | Import → search → inspect → copy works for a signed-in synthetic user at phone and desktop widths. Jobs/Applications links filter correctly and direct refresh works. |
| 4. Deletion and pilot | Person, source, directory and account deletion pass preservation/isolation tests. No PII in telemetry. Disabled providers show accurate status. Deploy to pilot once staging smoke tests pass. |
| 5. Outlook | App registration and consent confirmed. Sandbox mailbox passes metadata, restart, reconnect and disconnect tests under the provider flag. |
| 6. X, Instagram and referral paths | Verify each provider independently. Ship sharing only with explicit per-viewer consent and revocation. Evaluate natural language after evidence-grounded search is reliable. |

For the first 12-hour pass, budget 2 hours for the foundation, 3.5 for import, 3 for the directory and draft flow, and 3.5 for deletion and release checks. Check scope after import. Defer provider work and stretch polish if the import or privacy checks need more time. Keep the pilot flag off if the P0 release gate fails.

Use synthetic tests at 1,000 and 10,000 contacts. Proposed staging targets are p95 warm search under 500 ms and the largest supported import under 10 seconds. If the synchronous path misses the budget, lower caps for P0 or design a private expiring upload and worker flow as a separate slice. Before pilot, back up the database, upgrade staging, verify both deployed revisions, then roll out migration → API → frontend → pilot flag. Roll back via feature flag and last compatible app release. Preserve imported data through any rollback.
