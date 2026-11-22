# Jingalala Network Engine feature status

**Archived tracker.** Update the [revised feature status](network-engine-status-v2.md) as work progresses.

**Last updated 21 November 2026 · PRD v1.1 · Audited tree `01b0b9d1` / `18ebd954`.** The [system design](network-engine-design.md) is the implementation reference. This file tracks Network-specific delivery. “Reusable” means the component exists in another feature. “Verified” requires evidence for the Network feature itself.

## Completed work

| ID | Status | Evidence |
|---|---|---|
| DISC-01 | Complete | Reviewed the attached PRD and compared its ZIP audit with the actual checkout and relevant legacy branch. |
| DISC-02 | Complete | Audited production router registration, file request limits, account deletion, existing contact ownership and provider code. Local Alembic head checked. |
| DISC-03 | Complete | Recorded provider gates, P0 scope, technical decisions, release sequence and feature acceptance checks in these documents. |
| DELIVERY | Planned | No Network database schema, route, UI, connector or production rollout exists in the audited checkout. Existing founder outreach and invite-friends features are separate. |

### Reusable foundations

| Component | Status | Evidence and remaining work |
|---|---|---|
| Verified user, API error and pagination conventions | Reusable | `src/api/deps.py` and `src/api/contract.py`. Network routes still need ownership tests and registration in the customer app. |
| UI shell, service client and draft editor patterns | Reusable | `DashboardLayout.jsx`, `ui.jsx`, `apiClient.js` and `JobOutreach.jsx`. Network page, review UX and copy-only template still need implementing. |
| LinkedIn export parsing pattern | Reusable | Existing résumé importer has ZIP bounds and CSV preamble support. A dedicated connections importer and realistic synthetic fixtures are needed. |
| Protected transport, tokens and deploy paths | Reusable | Existing Supabase auth, encrypted Gmail token patterns, Vercel SPA wildcard and worker deployment. Network OAuth state, provider grants, migration round-trip and production checks remain. |
| Evidence explanations | Reusable concept | Company graph and role hierarchy are legacy relevance signals. Implement Network explanations against user-owned evidence. |

## Delivery backlog

| ID | Priority and status | Deliverable | Acceptance evidence required |
|---|---|---|---|
| NET-01 | P0 · Next | Network tables, migration, registered models, scoped repository and flags | PostgreSQL upgrade, rollback rehearsal, correct purge and two-user isolation tests. Assert another user’s identifiers cannot read or mutate data. |
| NET-02 | P0 · Planned | Generic CSV preview and configurable column mapping | Fixtures cover BOM/Unicode, quoting, multiline and empty/duplicate headers, missing mandatory mapping, limits, and zero persisted contacts on preview. Depends on NET-01. |
| NET-03 | P0 · Planned | LinkedIn connections CSV and ZIP import | Extract only the supported member in memory. Cover missing emails, official headers and preamble, oversized or corrupt archive, unrelated members and duplicate candidate paths. Depends on NET-02. |
| NET-04 | P0 · Planned | Confirm/commit, identity matching, evidence and result history | Exact strong keys merge consistently. Same-name people stay separate, conflicting keys are reviewed or skipped, retry is idempotent, and deleted/foreign tickets are rejected. Validate counts and safe CSV issue export. Depends on NET-01–03. |
| NET-05 | P0 · Planned | Network nav, route, import workflow and source cards | Signed-in route loads on refresh. Accessible mobile and desktop mapping/review. Disabled connectors disclose actual availability. Depends on NET-02–04. |
| NET-06 | P0 · Planned | Directory search, filters and person details | Scoped name/company/title/source results, deterministic pagination, evidence links and freshness. Profile links use validated hosts. Synthetic performance probe. Depends on NET-01 and NET-04. |
| NET-07 | P0 · Planned | Copy-only introduction drafts and contextual links | Verified evidence is visible beside the draft. Jobs and Applications prefill company without changing application or credit state. Browser test verifies no send request. Depends on NET-05–06. |
| NET-08 | P0 · Planned | Delete contact, source, all Network data, and account purge | Tests prove surviving evidence is preserved, orphaned/unsupported data disappears, other tenants are untouched, and replay cannot recreate deleted data. Publish meaning of disconnect vs delete. Depends on NET-01 and NET-04. |
| NET-09 | P0 · Planned | Staging and production pilot | See release gate below. Record staging revision, CI, migrations and authenticated smoke checks before enabling the feature flag. Depends on NET-01–08. |
| NET-10 | P1 · Gated | Outlook delegated metadata connector | Entra registration and exact redirects, consenting test account, delegated permission, permitted fields, revocation behavior and tenant policy verified. Tests for one-time state and capped sync. |
| NET-11 | P2 · Gated | Official X connection import | Verified developer entitlement, scopes, cost caps, account-specific token storage and no fallbacks. Directional edges and pagination verified. |
| NET-12 | P2 · Gated | Instagram transfer or owned-export import | Verify Meta eligibility and schema, or review a real consented export and build a separate supported parser. Sample legacy profiles are not connector evidence. |
| NET-13 | P2 · Planned | Consent-based mutual network and explainable two-hop referral paths | Both edges observed, viewer permissions checked per query, revoke removes results, and no exposure of unshared address books. Requires a separate sharing design. |
| NET-14 | P2 · Planned | Natural-language search and advanced ranking | Benchmark against the deterministic directory, produce evidence-backed reasons, and prove no unauthorized tenant retrieval or personal data disclosure to a model provider. |

## Decisions and unresolved checks

| Date | Decision or open item |
|---|---|
| 2026-11-21 | Separate private directory from legacy outreach Contact and founder catalog. Use a copy-only flow and company filtering links. |
| 2026-11-21 | Use authenticated, bounded preview plus explicit commit for owned files. Store provenance, retain no original archive, and keep unverified sources out of automatic email matching. |
| 2026-11-21 | Preserve app’s default request cap for P0. Test representative ZIP/CSV sizes and local parser limits before freezing UX copy. |
| 2026-11-21 | Microsoft registration/consent, X project entitlement and Meta transfer eligibility are unverified. No provider keys or console accounts were inspected during this planning pass. |
| Before implementation | Confirm migration head on the actual target branch again, choose test fixture coverage for LinkedIn export variations, and resolve account-purge handling of future composite tenant constraints. |
| Before pilot | Confirm backup retention and deletion semantics, staging limits, latest production deployment target and pilot flag ownership. |

## Release gate and update protocol

- [ ] Two-user isolation, account purge, migration and deletion tests pass on PostgreSQL.
- [ ] Fresh signed-in user can import CSV and LinkedIn exports, review errors, confirm, search by company/title/name/source, inspect provenance and copy a draft.
- [ ] Retry and concurrency tests cover duplicate imports, changed preview inputs, deletion and tenant collisions.
- [ ] Mobile and desktop tests cover deep links, upload/preview/confirm, consent notice overlap, keyboard focus and error recovery.
- [ ] Provider cards are truthful with flags off, logs and analytics omit private contents, and the demo cannot access live data.
- [ ] Staging migration and API/frontend builds match the tested release. Production flag is off until authenticated smoke test passes.

When closing a feature, record **date, status, PR/commit, check or reproduction, environment and remaining risk** in its row or in a dated note below. Use `Implemented` for code in a branch, `Verified` after checks, and `Live` only after production confirmation. Add decisions here when they change scope or assumptions. Update the design document when an API or model contract changes. Keep secrets and private contacts out of both files.

**Next build task.** NET-01. Create the isolated data layer and migration, wire the flag and customer API, and prove tenant isolation and purge behavior before adding the importer.
