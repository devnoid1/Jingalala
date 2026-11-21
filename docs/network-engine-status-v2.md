# Jingalala Network Engine revised feature status

**Revision 2 · 21 November 2026 · Foundation in local development.** This supersedes the [original tracker](network-engine-status.md). The [revised design](network-engine-design-v2.md) is the implementation reference. Baseline repository audit was at `01b0b9d1`, the same tree as merged `18ebd954`. A feature counts as **Implemented** when the code exists, **Verified** when its acceptance checks pass, and **Live** after production confirmation. Existing Jobs, Applications, founder outreach and Inbox are reusable systems. Their deployment does not count as delivery of a Network feature.

## Completed

| Item | Status | Evidence |
|---|---|---|
| PRD and legacy repository audit | Complete | The original plan recorded LinkedIn, X, Instagram and contact intelligence findings. The revision identifies what remains reusable and where fresh code is needed. |
| Design review and upload decision | Complete | The review was read as feedback. Revision 2 adds the Applications loop, client-side archive extraction and resumable uploads within existing request limits. |
| Revised implementation plan and tracker | Complete | P0 acceptance criteria, approval gates and deferred features are recorded below. |

## P0 pilot backlog

| ID | Status | Feature | Acceptance evidence |
|---|---|---|---|
| NET-01 | **Verified locally** | Private model, migration, registered routes and feature flag | 21 Nov 2026, local worktree, migration `2b814d6c9ef0`. PostgreSQL 16 upgrade/downgrade/re-upgrade and eight Network tests passed. Composite FKs reject another tenant’s person, source or evidence. Read/delete routes require auth and default to off under `NETWORK_ENABLED`. Foundation checkpoint `759825c5`. Production rollout is pending. |
| NET-02 | **Core deletion verified locally** | Deletion and data lifecycle | 21 Nov 2026, disposable PostgreSQL 16. Person/source/directory/account deletion and the ownership collision regression passed. Surviving evidence reprojects name, company and title. Staged batch cleanup and stale upload retries passed local deletion checks. Worker and confirmation races remain for NET-04. Splitting identities whose only linking evidence was deleted depends on NET-05. |
| NET-03 | **Verified locally** | Local CSV/ZIP extraction and preview/mapping | 21 Nov 2026, local worktree. Signed-in `/app/network` is behind the off-by-default `VITE_NETWORK_IMPORT_PREVIEW` build flag. A worker reads a bounded CSV or one `Connections.csv` member from a ZIP. Ten parser tests cover a 30,000-row local preview, delimiter overrides, and conservative LinkedIn URL mapping. Chrome checks at both widths below confirmed delimiter correction and keyboard focus returning to the picker after clearing. Browser passed at 390 px and 1440 px with no write requests, and signed-out and demo routes expose no picker. No production rollout. |
| NET-04 | **Verified locally** | Resumable import sessions and authoritative commit | 21 Nov 2026, local worktree. Session creation, generation checks, and byte-bounded batch staging (PUT /imports/{id}/batches/{index}) verified. Authoritative preview (POST /imports/{id}/preview) inspects staged batches and calculates dedupe/match counts. Atomic commit (POST /imports/{id}/commit) under directory lock resolves identities into network_people, network_sources, and network_evidence, enforces category sum integrity (created + matched + skipped + invalid == total), safely deletes staged data, and provides owner-scoped durable confirmation receipts. Browser upload flow seamlessly transitions from staging to review to atomic commit. 25 pytest tests, ruff check, 48 frontend tests, and npm run check passed. |
| NET-05 | Planned | Dedupe, provenance, freshness and safe import report | Separate people with the same name. Merge trusted identities deterministically across batches, handle conflicts explicitly, and show export/import dates with their proper meaning. Report categories sum to rows seen. |
| NET-06 | Planned | Private directory, normalized search and company aliases | Tenant-scoped search by name, company, title and source. Curated aliases and trusted job data improve matching. Unsupported matches remain separate. User overrides are reversible and tenant-local. |
| NET-07 | Planned | Cold start and trust UI | Step-by-step LinkedIn export help, local “I requested my export” state, fictional demo, honest source status, “What we store,” and a discoverable delete control. No connectivity with real sources in the demo. |
| NET-08 | Planned | Jobs/Applications links and copy-only referral requests | Job and application links prefill company context. Copy works on phone and desktop, with no sender call, credit charge or application/referral stage update. |
| NET-09 | Planned | Application referral timeline and in-app follow-up | Only explicit user actions record requested/replied/referred. Verify idempotency, application ownership, the approximately seven-day reminder and its dismissal, and independent application stages. |
| NET-10 | **Gate** | Privacy, pricing decisions and opt-out-aware metrics | Approve third-party data handling, applicable GDPR/DPDP review, searchable storage, lapse retention, backup expiry and anti-abuse terms. Decide on zero-credit core actions. Aggregate events exclude private contents and respect opt-out. |
| NET-11 | Planned | Staging and production pilot | Staging migrations, 30k import benchmark, signed-in end-to-end tests, rollout flags, and API/frontend compatibility all pass. Record actual supported limits and releases. |

## Follow-up backlog

| ID | Status | Feature | Gate or acceptance evidence |
|---|---|---|---|
| NET-12 | Planned · First follow-up | Referral packet | Uses the user-approved tailored résumé version, job link and editable grounded summary. Preview before export or share. No automatic sending. |
| NET-13 | Planned | Application-linked Inbox reply suggestions | Match only verified application tag/thread evidence. Ambiguous matches require review. A reply does not mark “Referred.” |
| NET-14 | Planned | Manual contacts, notes, “college friend” tags and title taxonomy | Label user-authored evidence, maintain provenance, test scoped edit/delete, and keep derived function/seniority distinct from claimed employment. |
| NET-15 | Planned | Google Contacts CSV, Outlook CSV and vCard presets | Review real supported formats with synthetic equivalents. Keep server validation and delete rules identical to P0. |
| NET-16 | Gated | Outlook or Gmail metadata sync | Confirm app grants, exact scopes, consent, sandbox fields, cost, revocation and API behavior. Outlook is the first candidate. Gmail metadata needs verification separate from Gmail send. |
| NET-17 | Gated | X and Instagram | Verify each official provider independently and keep disabled until entitlement, source data, limits, regions and isolation are proven. |
| NET-18 | Deferred | Network job badge, optional ranking, alerts and former-colleague suggestions | Keep network evidence separate from résumé fit. Label inference and respect alert preferences. |
| NET-19 | Deferred | Consented sharing and two-hop paths | Verify per-viewer access and immediate consent revocation. Both edges need observed or explicitly shared relationship evidence. |
| NET-20 | Deferred | Natural-language search and credit-priced AI drafts | Benchmark search before adoption. Use only user-visible evidence for drafting. Obtain a separate policy and pricing decision before model or credit use. |

## Open decisions and pilot checklist

- **Import limits.** The 2 MB request cap stays. Establish verified total upload bytes, per-row and per-session limits, ZIP expansion limits and the large-import worker threshold from staging measurements.
- **Privacy and retention.** Confirm encrypted DB and backups, staging expiry, user-facing purge wording, lapse retention, and backup recovery/expiry behavior. Decide whether field-level encryption is needed for stored searchable PII.
- **Pricing.** Proposed zero-credit import/search and manual workflows under existing access. AI pricing and subscription entitlements remain open.
- **Metrics.** Record the cohort and time window for import completion, searches per active Network user, copied requests, and referral-requested applications that reach Interview. Use synthetic telemetry acceptance tests and small-cohort suppression.
- **Provider approvals.** Microsoft and Gmail grants, X entitlement and Meta destination/access status remain unverified. No credentials, permissions or provider settings changed during planning.
- **Timebox.** Use the first 12 hours for an isolated foundation and import spike with a verification buffer. Re-estimate expanded P0 afterward. Additional presets, reply matching, AI and advanced UX are the first cuts.

**NET-04 batch staging ? 21 November 2026.** 37 SQLite Network and architecture checks passed, including simultaneous replay and deletion of staged data. PostgreSQL 16 migration `b1c47c8a293e` passed upgrade/downgrade/re-upgrade. The PostgreSQL-backed run passed 15 tests with one SQLite-specific skip. Schedule the idle-session expiry command before enabling uploads in a deployed environment.

**NET-04 staging review.** Validation logs contain only the trace ID and error count. The expiry sweep locks owners first and skips busy owners. Create retries use an owner generation that survives session removal. Locally verified with 38 SQLite Network/architecture checks and 21 PostgreSQL 16 Network checks, including a two-connection lock regression. One engine-specific check was skipped in each run. Migration `8e764ca75912` passed upgrade/downgrade/re-upgrade on PostgreSQL.

**NET-04 browser batch staging · 21 November 2026.** Browser preview now connects to the staging endpoints with an explicit upload action in MappingPreview. `extractMappedBatches` chunks rows into batches with exact mapped keys, bounded at 1,000 rows and 1 MiB per request. `networkService` wraps import endpoints for the signed-in workspace. Upload flow calculates SHA-256 of the contact file, verifies/initializes the session generation, resumes from acknowledged batch indexes, reports batch-by-batch progress, and provides cancellation and retry controls. All 48 frontend tests (including 4 batch upload tests), typecheck, prerender build, and compliance checks passed.

**NET-04 authoritative preview & atomic commit · 21 November 2026.** Server-authoritative preview (`POST /imports/{id}/preview`) inspects staged batches under directory lock, verifying complete contiguous batches and computing metrics (`totalRows`, `validRows`, `invalidRows`, `newContacts`, `existingMatches`, `duplicatesInFile`, and `previewVersion`). Atomic commit (`POST /imports/{id}/commit`) resolves canonical identities (`linkedin_url`), updates matching person records or creates new records, records provenance observations in `network_evidence` and `network_identities`, enforces the row count invariant, deletes staged batches and session data, and stores a receipt for repeat confirmation. The frontend `MappingPreview` in `NetworkPage.jsx` seamlessly displays the server preview cards and provides an explicit "Confirm and import" commit action. All 25 network tests, 17 architecture tests, `ruff check src/jobify`, 48 frontend tests, typecheck, production build, prerender, and compliance checks passed.

**Next task.** Deliver NET-05 / NET-06: tenant-scoped searchable private directory (`GET /contacts`, search by name/company/title/source, pagination, company aliases, and freshness indicators).

**Foundation regression check · 21 November 2026.** 52 Network, customer API, architecture and Supabase auth tests passed locally with a temporary Starlette/httpx compatibility adjustment in the test runner. The eight Network tests also passed directly on PostgreSQL 16 after the migration round-trip. Ruff and Python compilation passed for the affected modules.

**Foundation review fixes · 21 November 2026.** The app now enables foreign keys on every SQLite connection, account purge locks the user before deleting dependent rows, and deleting a source only projects a title supported by evidence for the selected employer. The PostgreSQL 16 migration round-trip passed again, with 11 Network tests passing and the SQLite-only check skipped. The SQLite regression run passed all 56 tests using the temporary test-runner adjustment above. Ruff and Python compilation passed.

**Browser import preview · 21 November 2026.** Local limits are 64 MiB for ZIP files, 16 MiB for CSV or the expanded member, and 30,000 rows. Only a bounded sample returns from the worker to the UI. Choosing or mapping a file keeps data in memory and creates no server contact. The frontend check passed with the preview enabled, including all 42 tests and a production build. The local shell used Node 24. End-to-end import and per-user capacity still require NET-04 staging verification.

**NET-04 confirmation review.** Confirm requires a preview version. A database receipt is written in the same transaction as the import and is deleted with its source. Browser resume checks the active manifest and skips acknowledged batches. Review and commit share field validation, and matching preserves employer and title consistency. Chrome at 390 and 1440 px passed interrupted upload, same-file reselect, and confirmation retry with a synthetic API fixture. The 30,000-contact end-to-end benchmark remains open. Migration d2748b31f960 passed a PostgreSQL 16 round trip.

When a feature moves forward, update the row with **date, status, PR or commit, validation evidence, environment, and remaining risk**. Mark production delivery separately from merge and CI. Update the design when a schema or API contract changes. Keep contact content and secrets out of both documents.
