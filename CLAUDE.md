# CLAUDE.md: NEXUS / Job Finder + Jobify

Agent and contributor context. Auto-loaded by Claude Code every session, so keep it dense, current, and true. Human-facing overview and run steps are in `README.md`. **These two files are the only docs in this repo.** Don't create new `.md` docs. Update this file when architecture, rules, or the MVP state changes, and put per-module rationale in module docstrings.

---

## 1. Hard rules (apply to every task)

**NEVER**
- Auto-apply, auto-send email, or post to any social platform without explicit user approval. `AUTO_SEND_EMAILS=false` stays the default.
- Scrape LinkedIn, X, or Google result pages directly, or automate a social account. Lead search uses official key-based APIs only (Google CSE, Serper).
- Invent experience, metrics, company facts, or comp numbers. Everything traces to `data/resume.txt`, `config/profile.yml`, or `config/target_companies.yml`.
- Hardcode candidate data in code. Read it from config.
- Recommend applying to roles that score below 50%.
- Put a secret in a `VITE_*` variable, or commit `.env*`, keys, or personal data.
- Use free-form application statuses (see §3).

**ALWAYS**
- Read `config/profile.yml` + `data/resume.txt` before evaluating fit or writing outreach. Cite resume lines when justifying a score.
- Regenerate `data/applications.md` (`python -m src.tracker`) after any status change.
- New API routes: require auth by default and filter every query by the current user (§6).
- Validate with the smallest relevant check: `python -m compileall src main.py`, the targeted `pytest` file, `ruff check src/jobify` (strict profile in `src/jobify/ruff.toml`), and `npm run check` in `jobify/`.
- Route dependencies: `user: User = CURRENT_USER, db: Session = DB_SESSION` from `src/api/deps.py` (not `Annotated` until FastAPI is upgraded past 0.104).
- Keep diffs to one concern each. Don't refactor business logic unless asked.

---

## 2. `/nexus` command routing

| Command | Action |
|---|---|
| `/nexus` / `/nexus help` | Show this table |
| `/nexus tracker` | `python -m src.tracker`, then show `data/applications.md` |
| `/nexus status <id> <Status>` | `python -m src.tracker --update <id> <Status>`, then regenerate |
| `/nexus pipeline` | Process `data/pipeline.md` (§4) |
| `/nexus scan <query>` | `python -m src.cli scan "<query>"` |
| `/nexus verify` / `dedup` / `normalize` / `digest` | `python -m src.cli <same>` |
| `/nexus drafts` | `python -m src.cli drafts` (review queue; `send <id>` only after the user approves) |
| `/nexus deep <company>` | WebSearch the company's AI/eng strategy, open roles, and culture. Feed new signals via `SignalScoutAgent.ingest_signal()` |
| `/nexus agents [tier1]` | `python -m src.agents.orchestrator --stage daily [--tiers 1]`, then show `data/agent_run_report.md` |
| `/nexus leads` | `... --stage leads [--categories funding ats yc]` |
| `/nexus networker <co>` | `... --stage networker --company "<co>" [--jd "<text>"]` |
| `/nexus prep <co>` | `... --stage interview-prep --company "<co>" [--role "<title>"]` |
| `/nexus pitch <co>` | `... --stage pitch --company "<co>" [--jd "<text>"]` |
| `/nexus mock <co>` | `... --stage interview-questions --company "<co>" [--num-questions 5]` |
| `/nexus negotiate <co> <lpa>` | `... --stage negotiate-counter --company "<co>" --offer <lpa>` (benchmark only: `negotiate-benchmark`) |
| `/nexus learn` | `... --stage weekly-learning` |

`...` = `python -m src.agents.orchestrator`.

---

## 3. Domain model

**Tracker statuses (canonical, CLI + `data/applications.md`):** `Ready` · `Outreach` · `Applied` · `Replied` · `Interview` · `Offer` · `Rejected` · `Skip`

**Lifecycle state machine (`src/lifecycle.py`, API):** `saved → ready → applied → interview → offer → negotiation → accepted`. `rejected` can be reached from any active stage and is terminal.
- `applied` only after proof is logged (`POST /api/applications/{id}/proof`). External actions are never silently marked as done.
- `negotiation → accepted` requires explicit UI confirmation.
- "Do This Next" returns exactly one action per opportunity: `GET /api/action-queue`, `POST /api/opportunities/{job_id}/do-next`, `GET /api/opportunities/{job_id}/brief`, `POST /api/applications/{id}/transition`.

**Jobify Kanban stages:** `applied, interview, offer, rejected, ghosted`. These are not the same as the backend vocab, so the mapper must translate (§6).

**Fit rubric** (used by `/nexus pipeline` and `agent_03_fit_scorer.py`, deterministic):

| Role match | Career level | Tech stack | Remote/location | Company stage | Growth | Comp vs target |
|---|---|---|---|---|---|---|
| 25% | 15% | 20% | 10% | 10% | 10% | 10% |

Score 0–100. **≥65% = worth applying**, <50% = never recommend.

---

## 4. `/nexus pipeline` procedure

1. Read `data/pipeline.md` and take the rows whose Status is empty or `pending`.
2. For each URL: fetch the JD (WebFetch, or Playwright if needed), then score it with §3 against the resume and profile.
3. Report company, role, match %, matched skills (with resume citations), gaps, and a recommendation.
4. Summarise the count processed and the top 3 by fit. **Don't apply or send anything.** Surface the results for the user.

---

## 5. Architecture map

```
Job APIs/feeds (Adzuna, Careerjet, USAJobs, JobDataAPI, Arbeitnow, Remotive, Greenhouse/Lever, …)
  → src/job_sources/         ONE entry point: concurrent fetch → dedupe → bulk store into `jobs`
  → src/job_processor.py     AI match scoring + content generation
  → src/email_engine/, src/email_discovery.py      contact email discovery
  → src/contact_intelligence/                      decision-maker graph ranking (PageRank)
  → src/personalization/     company research, HookGenerator, EmailComposer
  → src/outreach/            timing, A/B, follow-up scheduler (draft → approve → send)
  → src/feedback/            hook-type / send-hour learning
  → data/applications.md     human-readable tracker
```

| Concern | Where |
|---|---|
| App bootstrap, most routes | `main.py` (FastAPI, lifespan, CORS ~L920, router includes) |
| Company lists + miners | `src/company_sources/registries/` (Tier 1, Nifty 500, S&P 500, Shark Tank, accelerators, startups.gallery; data only, no network) and `src/company_sources/miners/` (all built on `base_company_miner`). New registries/miners go here, not flat in `src/` |
| Repo layout | `scripts/` one-offs (`scripts/dev/start.sh` = local API + Celery + Flower) · `infra/` external deploy assets (`cloudflare/`, `n8n/workflows/`, `synology/`) · `docker/` per-service Dockerfiles |
| Jobify product API | `src/jobify/routers/` (me_jobs, applications, gmail, inbox, founders, portfolio, chat; thin) + `src/jobify/services/` (logic, `scoped()` queries). New Jobify endpoints go here. Shared pieces stay outside: `src/api/contract.py`, `src/services/credit_service.py`, `src/services/inbound_email_classifier.py` |
| Other routers | `src/api/routers/*.py` (ops, agents, auth, billing, legacy kanban/mailbox/portfolio/telegram), `src/vc_intelligence/api.py`, crawler, sidekick, nextraise, workday, startups_gallery |
| Auth | `src/auth/dependencies.py` (Clerk RS256 via JWKS + auto-provision, HS256 legacy, `require_admin`, `is_public_path`), `jwt_handler.py`, `crypto.py` |
| Settings | `src/config.py`. `env`, `database_url` (default SQLite `jobs.db`), `cors_origins`, `frontend_url`, `clerk_*`, `default_signup_credits=50`, `auto_send_emails=False`; the default `jwt_secret_key` is blocked when `ENV=production` |
| Models / DB | `src/models.py` (`User.clerk_user_id` exists), `src/database.py`, `alembic/` (baseline `b4686927ddeb` + one revision per Jobify phase; head `6d4a7e2b9c13` (`payment_events` + `users.dodo_subscription_id`). Every module with `__tablename__` classes must be listed in `src/model_registry.py` (loaded by `alembic/env.py` and `src/database.py`), or autogenerate will offer to drop its tables) |
| Billing / credits | `billing_router.py` + `billing_service.py` (Stripe; webhook paths also reserved for Dodo), `credit_service.py` (`CREDIT_COSTS`, `SELECT … FOR UPDATE`) |
| AI providers | `src/ai/unified_ai_service.py`: cascade Ollama → Gemini → OpenAI/Anthropic/Groq. Ollama isn't available on PaaS |
| Background | `src/tasks.py`. Procfile: `api`, `worker` (concurrency 4), `beat` (exactly one), `flower` :5555 (internal only). Beat: `refresh_job_catalog` twice daily (`CATALOG_REFRESH_HOURS_UTC`, default 08:00 + 20:00 IST; queries from `CATALOG_QUERIES`) scrapes into the shared `Job` table only; Gmail sync hourly; ghosted sweep daily. **No scheduled task may send email** (`tests/test_catalog_refresh.py`). `run_full_pipeline` (single-candidate) and `send_outreach` (honours `AUTO_SEND_EMAILS`) are manual only. Each refresh is a `catalog_refresh_runs` row (ok/partial/failed/running); `GET /api/admin/catalog-runs` (`require_admin`) shows history, `stuck` runs and `stale` (no success in `CATALOG_STALE_AFTER_HOURS`=26). Deploy: `render.yaml` (worker + beat `numInstances: 1`), `fly.toml` (`[processes]` app/worker/beat; run `fly scale count beat=1`), `docker-compose.prod.yml` (`celery_worker`, `celery_beat`). **Beat must be exactly one instance** |
| Job fetching | **`src/job_sources/` is the only fetch entry point** (`fetch_jobs`, `fetch_and_store`, `upsert_jobs`; CLI `python -m src.job_sources --list`). 52 sources in `sources/`: `apis.py` (13 keyed: Adzuna, Reed, Jooble, Findwork, CareerOneStop, JSearch, TheirStack, France Travail, JobDataAPI, AIDevBoard, FantasticJobs, Careerjet, USAJobs), `feeds.py` (12 keyless JSON), `rss.py` (12 RSS via feedparser), `ats.py` (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Teamtailor; companies in `job_sources/ats_boards.yml`), `scrape.py` + Rippling/Workday (opt-in, `JOB_SOURCES_ALLOW_SCRAPING`). LinkedIn/X/Google results never registered (test enforces). Used by catalog refresh (`tasks._scrape`), `JobProcessor`, `/api/providers/sync`, the autonomous crawler. One shared SSL context in `sources/_http.py` (per-client contexts were 75% of fetch time). Deleted legacy layers: `api_scraper`, `selenium_scraper`, `scrapers/orchestrator`, `google_career_scraper`, `celery_crawler_tasks`, `job_data_providers.search_all`. New sources go in `job_sources/sources/`, never elsewhere |
| CLI | `src/cli.py`: tracker, verify, dedup, normalize, digest, pipeline, drafts, send, skip, status, scan, process-async, vc-seed-100, vc-scrape-*, vc-cron |
| Deploy | `Dockerfile`, `docker-compose{,.dev,.prod}.yml` (postgres, redis, api, celery_worker/beat/flower, telegram_daemon, frontend, ollama), `render.yaml`, `fly.toml` |
| CI | `.github/workflows/deploy-frontend.yml`, `security-scan.yml`. No backend test CI yet |

### Agent layer (`src/agents/`)

Contract: `AgentContext` in, `AgentResult{ok, summary, data, warnings}` out (`base.py`). Agents use local `config/profile.yml` and `config/target_companies.yml` when present; otherwise they load the empty `*.example.yml` templates and never invent candidate facts. Every agent falls back to a labelled result when keys or network are missing, and none raises. Each one can run standalone: `python -m src.agents.agent_NN_name`. HTTP: `/api/agents/*` (`agents_router.py` → `src/services/agents_service.py`). The orchestrator only writes `data/agent_run_report.md` and `data/agent_state.db`.

| # | Agent | Key behaviour |
|---|---|---|
| 1 | SignalScout | Funding/IPO/leadership signals from `target_companies.yml`; hot <45d, stale >180d; `ingest_signal()`; no web scraping |
| 2 | ATSHunter | Probes public Greenhouse/Lever/Ashby JSON boards by slug; 403/404 is silent |
| 3 | FitScorer | The §3 rubric, deterministic, no LLM |
| 4 | ResumeTailor | Re-ranks profile differentiators by JD overlap; LLM polishes wording only and never adds facts |
| 5 | ContactMapper | Wraps `contact_intelligence`; skips Tier 3 by default; 7-day cache |
| 6 | OutreachComposer | Feeds the exact signal into `HookGenerator`/`EmailComposer`; falls back to a template |
| 7 | PriorityScheduler | fit + signal decay (30d half-life) + tier boost + learned multiplier; **daily cap 8** |
| 8 | InterviewPrep | Manual, on `Interview` status; dossier from signals + `CompanyResearcher` (7d cache) + industry heuristics |
| 9 | FeedbackStrategist | Tests whether Tier 1 really out-converts Tier 2/3; `MIN_SAMPLE_SIZE=5`, `DAMPENING=0.5`; writes `tier:N` multipliers |
| 10 | ChallengeSolver | Only publicly evidenced challenges (JD pain points via `jd_analyzer`, else signal type); proof points traceable to the resume |
| 11 | QueryHunter | 30 queries from `boolean_queries.yml` via CSE/Serper → `boolean_leads` table (`new→reviewed→converted`); with no key it just prints the queries |
| 12 | Influencer | LinkedIn/X drafts only, never posts |
| 13 | Pitcher | WIN one-pager composed from #10/#4 output; warns when generic |
| 14 | Interviewer | Stateless `generate_questions()` / `score_answer()` (STAR regex + specificity, optional LLM) |
| 15 | Negotiator | Uses only `comp_benchmark_inr_lpa` + profile comp; anchor between your floor and the company max; with no benchmark it uses a labelled +12% fallback |
| 16–26 | Interviewer profiler, proof-of-work "fabricator", anti-ghosting SLA, frontier-AI radar, reverse headhunter, geo-arbitrage, web3 bounties, exec decision memo, system-design whiteboard, exec outreach drip, architecture sandbox | **Experimental**, in `src/experimental/{agents,services}/` (kept out of `src/agents`/`src/services` on purpose). Not wired into orchestrator stages or `/api/agents/*`, but their services are still reachable through legacy `main.py` routes, the Telegram bot (`src/telegram_bot/command_router.py`) and `scripts/run_*_pipeline.py`; tests: `tests/test_sprint{1..6}_features.py`. Audit each against §1 before using or shipping. #17 and #25 (and #16's interviewer profiling) carry the highest risk of fabrication or spam |

Orchestrator stages: `daily`, `interview-prep`, `weekly-learning`, `leads`, `networker`, `pitch`, `interview-questions`, `negotiate-benchmark`, `negotiate-counter`.

### Sources of truth (read before generating content)

`data/resume.txt` · `config/profile.yml` · `config/target_companies.yml` · `config/boolean_queries.yml` · `data/applications.md` · `data/pipeline.md`. All of these are personal data: never paste them into public artifacts, logs, or commits.

---

## Production MVP (Jobify)

Goal: ship **Jobify** (`jobify/`, copied from `devnoid1/Jobify` @ `89b2570` on 2026-11-05, without history) as the only UI on this FastAPI backend. `frontend/` and `extension/` are being retired (§9).

### 6. Jobify frontend rules

- Stack: React 19, Vite 8, Tailwind 4, React Router 7, `@clerk/react`, Motion, Lucide. TypeScript entry `src/main.tsx`; the rest is mostly `.jsx`. Node 22. Deploys to Vercel (`jobify/vercel.json`: SPA rewrite, security headers, report-only CSP). The Vercel project builds from the monorepo root: root `vercel.json` mirrors `jobify/vercel.json` (sync test in `tests/test_production_deployment.py`) and `.vercelignore` uploads only `jobify/`, else Vercel detects the FastAPI backend as a Python app.
- Routes: `/` marketing · `/signin` (Clerk) · `/plans` → `/checkout` · `/demo/{chat,jobs,applications,founders,portfolio}` (no auth, fixtures) · `/app/{…}` (Clerk session).
- **Integration seam = `jobify/src/services/*.js`** (application, auth, chat, founder, job, newsletter, portfolio). Pages import services only, never `mocks/` or `fetch`.
- `import.meta.env` is read **only** in `src/config/env.js`. `hasApi` is true when `VITE_API_BASE_URL` is set.
- Server calls go through `src/lib/apiClient.js` (sends `Authorization: Bearer <Clerk JWT>`, throws `ApiError{status, code, message}`). Call `getToken()` on every request and never cache it. 401 → sign-in; 402 → `CREDITS_REQUIRED` → "Choose a plan".
- Wiring a service: keep its exported names and return shapes. Swap the mock body for `api(...)`, but keep `mode === "demo" || !hasApi ? mock : api(...)` (**`/demo` must never call the API**). Put backend↔UI field mapping in `src/services/mappers/*.js`, then delete the matching `src/mocks/*.js` once it's unused.
- Env: `VITE_CLERK_PUBLISHABLE_KEY`, `VITE_API_BASE_URL`, `VITE_NEWSLETTER_ENDPOINT`, `VITE_SUPPORT_EMAIL`. Vite bakes these in at build time, so a change needs a redeploy.

### 7. Backend state (verified in code, 2026-11-05)

| Area | State | Gap |
|---|---|---|
| Clerk auth | Session token has no email by default → users stored as `user_…@clerk.user`. Add `{"email": "{{user.primary_email_address}}", "name": "{{user.full_name}}"}` under Clerk → Sessions → Customize session token. ✅ `get_current_user` verifies RS256 via JWKS (`CLERK_ISSUER` / `CLERK_JWKS_URL`), auto-provisions `User` with signup credits; **fails closed when JWKS isn't configured**; `azp` checked against `CLERK_AUTHORIZED_PARTIES`; `dev_token_admin` needs `ALLOW_DEV_AUTH_TOKENS=true`. ✅ Svix-verified webhook `POST /api/auth/webhook/clerk` | Webhook skips verification when `CLERK_WEBHOOK_SECRET` is unset outside production. Test helper: `clerk_auth` fixture in `tests/conftest.py` |
| Route protection | ✅ `enforce_auth_unless_public` is an **app-level dependency**: every route needs a token unless `is_public_path()` allows it | New public routes (e.g. Gmail OAuth callback) must be added to `is_public_path`. Admin-only actions still need `require_admin` |
| Default admin | ✅ Fixed 2026-11-05: `init_db` used to seed `admin@jobfinder.ai` / `admin123` superuser on every startup, and `/api/auth/login` is public. Now opt-in (`SEED_DEV_ADMIN` + `DEV_ADMIN_PASSWORD`, never production); login refuses `admin123`; `require_admin` = `is_superuser` only | Any DB started before this fix contains that user: delete it or set a new password | `multi_tenant_enabled=True` by default. Only with `MULTI_TENANT_ENABLED=false` and `ENV≠production` do anonymous requests act as the first/admin user | Never deploy with `MULTI_TENANT_ENABLED=false` |
| Credits top-up | ✅ `/api/auth/credits/topup` now `require_admin` | It credits the **caller** (`user.id`), not a target user. Fix it before admins rely on it |
| CORS | ✅ Production: only `CORS_ORIGINS` + `FRONTEND_URL`. Elsewhere: those plus any `localhost`/`127.0.0.1` port (the old any-origin regex with credentials is gone; regression test in `test_groundwork_contract_auth.py`) | Staging must list its exact frontend origin in `CORS_ORIGINS` |
| Tenant isolation | `user_id` column on Application, Contact, CreditTransaction, MailboxAccount, OutreachRecord, Resume, TelegramConnector (checked via `__table__.c`). `scoped()` in `src/api/contract.py` raises on models without it | No `user_id`: CandidateProfile/Experience/Project, InboundRecruiterMessage, XOAuthToken, OutreachFunnelEvent, TargetCompanyRecord, PortfolioChatLog. Add it before exposing these per-user. Job/VC tables are shared catalogs: per-user state goes in join tables |
| Migrations | ✅ `b4686927ddeb` regenerated as a full baseline (26 tables, `alembic check` clean); compose runs `alembic upgrade head` | Existing create_all DBs: run `alembic stamp head` once. One new revision per phase |
| Mailbox / Gmail | **Simulated**: legacy placeholder `candidate@example.com`, `/simulate-inbound` | Real Google OAuth (`gmail.readonly`, encrypted refresh token, Celery sync); remove simulate in production |
| Chat | ✅ Phase 6: conversations CRUD + SSE send; `CHAT_PROVIDER` chain (echo · ollama · openrouter · hf · custom) via one OpenAI-compatible adapter. Verified live with local Ollama qwen3:8b | Production provider/key not chosen (compare with `python -m scripts.chat_eval`); agent tools; side effects need a second confirm call |
| Portfolio | ✅ Phase 5: draft/publish/regenerate; public `GET /api/portfolio/{username}` serves the publish-time snapshot only | No hosted public page yet (the API returns JSON; Jobify has no `/p/:username` route). Legacy RAG portfolio deleted |
| Billing | Stripe only; backend plans free/$29/$59/$99 vs Jobify $5/$8 | One plan catalog served by `GET /api/billing/plans`; idempotent webhooks; webhook-only entitlement |
| Response shape | ✅ All errors → `{error:{code,message,…}, detail}` (402 → `CREDITS_REQUIRED`); `paginate()` → `{items,total,page,pageSize}`; `scoped()` tenant filter (all in `src/api/contract.py`) | Per-feature mappers to the Jobify field names |
| Legal/risk surface | Anti-bot scraping (stealth/camoufox/nodriver), email permutation, Common Crawl email mining, Workday/NextRaise auto-apply, founder email harvesting, `sidekick-desktop` "screen-share invisible" interview HUD | Keep out of the SaaS image/product until reviewed (ToS, GDPR/DPDP, anti-spam) |

### 8. Screen → endpoint map

| Jobify screen / service | Backend today | Needed |
|---|---|---|
| Sign in · `authService` | Clerk verification ✅, `/api/auth/me` (credits_balance) | `/me` returns user + plan + credits; retire password register/login for customers |
| Jobs · `jobService` (`workModes, types, countries, skills, minSalaryUsd, maxYears, matchOnly, sort`) | `GET /api/jobs` (page, limit, search, region, experience_level, years_of_experience, date_posted, tech_stack, source, has_remote, sort_by/order), `GET /api/jobs/{id}` | Param mapper; per-user match % from CandidateProfile; `user_jobs` saved/applied. "Mark applied" only records it and never submits to the employer |
| Applications · `applicationService` | `/api/kanban/board`, `/cards`, `PATCH /cards/{id}/stage`, `/next-action`, `/email-provenance` | Card CRUD, notes, interview events, offer fields, stage-vocab mapping; "ghosted" after 30 days of silence via Celery beat |
| Founders · `founderService` | `/api/vc/*` | search/country/industry/hiringOnly filters; per-user **unlock** that debits credits; emails returned only after unlock |
| Chat · `chatService` | ✅ `/api/conversations` (Phase 6, echo stub) | Real model; outreach returns a draft for approval |
| Portfolio · `portfolioService` | ✅ `/api/portfolio` (Phase 5) | Public page renderer |
| Plans/Checkout | `/api/billing/plans`, `create-checkout-session`, `create-portal-session`, `webhook` | Real redirect, webhook-driven plan, subscription UI |
| Credits counter | `/api/auth/me`, `/credits/history`, `CREDIT_COSTS` | The server decides cost; the UI refetches after a spend and never decrements locally |

### 9. MVP plan: backend conforms to Jobify (decided 2026-11-05)

**Principle:** the frontend is the spec. `jobify/docs/INTEGRATION.md` and the return shapes in `jobify/src/services/*.js` define the API, and the backend changes to match. Frontend changes are limited to swapping service bodies to `api(...)` (keeping the `/demo` mock branch) and removing "simulated" labels once a feature is real.

**Decisions:** existing `/api/*` routes are **replaced** in place (`VITE_API_BASE_URL=https://<host>/api`) · `frontend/` and `extension/` are **retired**, so their routes can be reshaped or deleted freely · payments via **Dodo** (merchant of record, which handles GST/tax) at **Jobify `plans.js` prices**: Free (50 signup credits) + **Pro $4/month or $40/year, 1,500 credits** (Basic was retired 2026-11-10; two prices only) · Jobs/Founders data = **everything currently in the DB** (legal review is the user's accepted risk, so flag it, don't block) · **real Gmail OAuth in the MVP** · Chat LLM provider **deferred**.

**Cross-cutting: ✅ done 2026-11-05** (global auth, fail-closed Clerk + `azp`, contract envelope/`paginate`/`scoped`, credit costs, Alembic baseline, `clerk_auth` test fixture, `env.example`). Tests: legacy endpoint tests run single-tenant via an autouse fixture in `tests/conftest.py`; Jobify-phase tests must use `clerk_auth`. The 22 long-standing failures were fixed on 2026-11-09 (see Testing rules below). Original checklist for reference:
- Global auth: wire `enforce_auth_unless_public` as an app-level dependency and keep `is_public_path` as the allow-list. Add an `azp` check. Add `CLERK_*`, `DODO_*`, `GOOGLE_OAUTH_*`, `TOKEN_ENCRYPTION_KEY` to `env.example`.
- Contract helpers in `src/api/contract.py`: `paginate()` → `{items,total,page,pageSize}`, plus an exception handler mapping every `HTTPException`/validation error to `{error:{code,message}}` (402 → `CREDITS_REQUIRED`).
- Tenant helper `scoped(query, Model, user)`. Every new route uses it, and pytest asserts user A can't read or write user B's rows.
- One credit table in `credit_service.CREDIT_COSTS`: `chat_message=5`, `founder_unlock=5` (matching `ChatPage.CREDIT_COST` and `mocks/founders.UNLOCK_COST`). The server debits; the UI refetches `/me/subscription`.
- Alembic: baseline the current models, then one migration per phase. Remove `migrate_database.py || true`.
- Test auth: inject a fake JWKS via `set_clerk_jwks_client()` in a pytest fixture.

| Phase | Jobify contract (paths under `/api`) | Backend work (reuse → new) | Size |
|---|---|---|---|
| **1. Me + Jobs** ✅ 2026-11-05 (`src/jobify/routers/me_jobs.py`, `src/jobify/services/jobs.py`, `tests/test_jobify_phase1.py`; frontend: `jobService.js`, `JobsPage.jsx`, `AppProvider.jsx`, `apiClient.isLive()`). Extra routes the UI needs: `GET /me/jobs/state`, `GET/PUT /me/profile` (matching profile on `CandidateProfile`, edited from the Jobs page; `profileService.js`). `/applied` only flags the job; the card comes from `POST /applications` (Phase 2), as `JobsPage.apply()` does. Match % is 0 until the user saves a profile (the Jobs page prompts for it). **Perf (2026-11-11):** the list ranks the newest `JOBS_SCAN_ROWS=5000` jobs from small columns only (see Performance below) | `GET /me`, `GET /me/subscription`; `GET /jobs?q&workModes&types&countries&skills&matchOnly&minSalaryUsd&maxYears&sort&page&pageSize`, `GET /jobs/:id`, `PUT /me/jobs/:id/saved`, `POST /me/jobs/:id/applied` | `User`/`get_current_user` → `Subscription` mapper (`subscription_tier`→`basic\|pro\|null`, status, `credits_balance`, `renewsAt`). `Job` → `toJob` mapper (`workMode`, `type`, `postedDaysAgo`, `skills[]`, `responsibilities[]`). Per-user `match` from `CandidateProfile` vs job, deterministic, in one function. **New** `user_jobs(user_id, job_id, saved_at, applied_at)`. `applied` also creates an `Application(stage=applied, source="jobs")`. Delete the old `/api/jobs*` handlers in `main.py` | M |
| **2. Applications** ✅ 2026-11-05 (`src/jobify/routers/applications.py`, `src/jobify/services/applications.py`, `tests/test_jobify_phase2.py`, migration `f9feca078a08`; frontend `applicationService.js` live/mock + error handling in `ApplicationsPage.jsx`). Events/offer stored as JSON (the UI replaces them wholesale), not a separate table. Ghosted: Celery beat `sweep_ghosted_applications` daily 03:15. `kanban_router` left in place (legacy, not used by Jobify). Gmail methods still simulated → Phase 3 | `GET/POST /applications`, `PATCH/DELETE /applications/:id` | `Application` (has `kanban_stage`, `email_subject`, `recruiter_*`). **Add** `company`, `position`, `notes`, `offer_salary`, `offer_deadline`, `source`, and make `job_id` nullable. **New** `application_events(id, application_id, title, at)`. Map stages to `applied\|interview\|offer\|rejected\|ghosted`. Celery beat marks `ghosted` after 30 days with no inbound mail. Retire `kanban_router` | M |
| **3. Gmail (real)** ✅ code 2026-11-05, live OAuth pending Google client (`src/jobify/services/gmail_sync.py`, `src/jobify/routers/gmail.py`, `tests/test_jobify_phase3.py`, migration `2d3379e61ccd`; hourly beat `sync_gmail_mailboxes`). Only messages matching the user's own applications are stored; email moves cards forward only. Legacy `/api/mailbox` unmounted (unscoped matcher let one user move another's cards) | `GET /gmail`, `POST /gmail/connect` → `{url}`, `POST /gmail/sync`, `DELETE /gmail` | Google OAuth web flow, scope `gmail.readonly`; public `GET /api/gmail/callback` with a signed `state`. Fernet-encrypt the refresh token in `MailboxAccount`. `sync` = Celery task → `InboundRecruiterMessage` → classify → advance cards (record provenance). `DELETE` revokes the token and purges bodies. Remove `/simulate-inbound`; the customer flow uses the signed OAuth callback. **External:** Google Cloud project, consent screen in *Testing* mode (≤100 test users) until verification/CASA | L |
| **4. Founders** ✅ 2026-11-06 (`src/jobify/routers/founders.py`, `src/jobify/services/founders.py`, `tests/test_jobify_phase4.py`, migration `bd61bb92804c`; frontend `founderService.js` live/mock, `FoundersPage.jsx` facets/async state). Extra routes: `GET /founders/facets`, `GET /me/founders/state`. Country derived from ccTLD/VC focus (else "Unknown"); hiring = open job in catalog with the same company name. Emails only for unlocked companies; unlock charges `CREDIT_COSTS["founder_unlock"]` once, concurrent duplicates refunded. **Data:** `python -m src.cli founders-import` imports user-supplied local datasets and company registries; no founder contact datasets are bundled. Optional local startup-gallery files are skipped when absent. **All imported emails must be treated as unverified**; companies without founders show "Founders not on file yet" and can't be unlocked (409 `NO_FOUNDERS`) | `GET /founders?q&country&industry&hiringOnly&page&pageSize`, `PUT /me/founders/:id/saved`, `POST /founders/:id/unlock` | `PortfolioCompany` + `CompanyFounder` → `Company{…, hiring, founders[{id,name,initials,role,linkedin,x}]}`. **The list never includes emails.** **New** `founder_unlocks(user_id, company_id)` (unique) and `user_saved_founders`. Unlock = one transaction: `deduct_credits(founder_unlock)` with `FOR UPDATE` → insert unlock → return contact fields. Unlocking again is free and idempotent | M |
| **5. Portfolio** ✅ 2026-11-07 (`src/jobify/routers/portfolio.py`, `src/jobify/services/portfolio.py`, `tests/test_jobify_phase5.py`, migration `7c1e5a9d2b40`; frontend `portfolioService.js` live/mock, async load + errors in `PortfolioPage.jsx`). Drafts are lenient (limits only) so autosave never drops edits; publish is strict (name required, http(s) links only) and snapshots into `published_content`. Unpublish keeps the username claimed. No leading/trailing hyphen (subdomain). Regenerate only fills empty fields / appends missing items from `CandidateProfile` + experiences/projects. Legacy RAG portfolio (`portfolio_router`, `portfolio_service`, `portfolio_rag_service`, `github_activity_service`; seeded a hardcoded personal profile) deleted 2026-11-09; its `candidate_knowledge_chunks`/`portfolio_chat_logs` tables remain until a cleanup migration | `GET/PUT /portfolio`, `POST /portfolio/publish {username}`, `DELETE /portfolio/publish`, `GET /portfolio/username-available?name=`, `POST /portfolio/regenerate` | **New** `portfolios(user_id unique, username unique nullable, status draft\|published, content JSON, updated_at)`. Username `^[a-z0-9-]{3,24}$` plus reserved words. Declare the static paths before `/{username}`. Public `GET /portfolio/{username}` serves published content only. `regenerate` builds deterministically from `CandidateProfile`/`CandidateProject` until the LLM is chosen | S–M |
| **6. Chat** ✅ 2026-11-07, echo stub (`src/jobify/routers/chat.py`, `src/jobify/services/chat.py`, `src/jobify/services/chat_providers.py`, `tests/test_jobify_phase6.py`, migration `7f9a78797b89`; frontend `chatService.js` live/mock, `apiClient.apiStream`, streaming render in `ChatPage.jsx`). SSE events: `user` · `delta {text}` · `done {message, creditsCharged}` · `error {code, message, refunded}`; pre-stream errors (402/404/422/503) are JSON. Charged on accept; refunded only if the provider fails before any text; Stop keeps the charge and stores the partial as `status=stopped`. Streaming writes use a fresh session (`get_session_factory`), not the request session. Provider = `ChatProvider` protocol; `CHAT_PROVIDER` is a fallback chain (moves on only before any text). `OpenAICompatibleProvider` covers Ollama/OpenRouter/HF/Qwen/Kimi/MiniMax/NIM; reasoning deltas and `<think>` blocks are never shown; Ollama gets `reasoning_effort=none` (reasoning tokens otherwise eat `max_tokens` → empty replies). System prompts forbid invented experience/metrics (placeholders instead) and Markdown. Prompt is grounded per request by `src/jobify/services/chat_context.py` (matching profile + portfolio draft + board company/role/stage; never application notes; email-derived/Clerk-id placeholder names excluded; ≤4,000 chars). Per-user limits `CHAT_RATE_PER_MINUTE`/`_PER_DAY` → 429 before charging. **QA 2026-11-07 (qwen3:8b):** with `CHAT_REASONING=false` it wrote user-requested fake claims in and got multi-step maths wrong; with reasoning on both passed (but 6–19 min/reply on CPU). Use reasoning on hosted GPU providers | `GET/POST /conversations`, `PATCH/DELETE /conversations/:id`, `POST /conversations/:id/messages {content, mode: ask\|agent}` (streamed, abortable) | **New** `conversations(id, user_id, title, mode, updated_at)` and `messages(id, conversation_id, role, content, usage, created_at)`. SSE response that stops on client disconnect. Debit `chat_message` per send. A `ChatProvider` protocol with an **echo/stub provider until the LLM decision**. Agent mode may only return drafts (never sends). First match the stream format `chatService.send` expects | M |
| **7. Payments (Dodo)** ✅ 2026-11-10, test mode (`src/services/billing_service.py`, `src/api/routers/billing_router.py`, `tests/test_dodo_billing.py`, migration `6d4a7e2b9c13`; frontend `billingService.js`, `CheckoutPage.jsx`). `POST /api/billing/create-checkout-session {target:'pro', interval}` → hosted Dodo checkout (`POST {host}/checkouts`, **no `/v1`**: 403) with the real `pdt_…` ids from `DODO_PRODUCT_PRO_MONTHLY/YEARLY` and `metadata{user_id,target,type,interval}`; prices live on the Dodo product, never from the client. Webhook `POST /api/billing/webhook/dodo` (Standard Webhooks, signature required): credits are granted **only on `payment.succeeded`**, once per payment id (`payment_events` unique key; a processing error returns 500 so Dodo retries); `subscription.active/renewed/on_hold/cancelled/expired` only change plan state; renewals without metadata match by `users.dodo_subscription_id`. Yearly grants 12 months of credits. Retired `basic`/`starter` are rejected at checkout (400). Dodo products: Pro Monthly $4, Pro Yearly $40 (Basic archived). **Live mode needs Dodo business verification** (Product Information Form) plus new live keys/products/webhook; set `VITE_PAYMENTS_LIVE=true` then | Dodo test-mode keys and webhook secret are set on the Vercel API project | M |
| **3b. Jobify inbox** ✅ 2026-11-06 (free; primary tracking path) | `GET /inbox`, `GET /inbox/messages[?applicationId]`, `GET /inbox/messages/:id`, `POST /inbox/messages/:id/reply`; public `POST /api/inbound/email` | Every user gets `name.xxxx@INBOX_DOMAIN` (`src/jobify/services/inbox.py`, `src/jobify/routers/inbox.py`, `tests/test_jobify_inbox.py`, migration `20fe69d7d131`). Shared ingest with Gmail in `src/jobify/services/mail_ingest.py`. All inbox mail is stored (job-only address); unauthenticated senders never move cards; reply-only, user-clicked, `INBOX_DAILY_SEND_LIMIT`. Frontend: `inboxService.js`, `InboxPanel.jsx`, address + Inbox button on Applications | S–M |

| **3c. Send from my Gmail** ✅ 2026-11-15, code (`src/jobify/services/gmail_send.py`, routes in `src/jobify/routers/gmail.py` under `/api/gmail/send*`, `tests/test_gmail_send.py`, migration `a1c7e3b59d02` (`gmail_send_accounts`, `outreach_sends`); frontend `gmailSendService.js`, `ComposeEmail.jsx`, "Write email" on Applications). **Cold outreach leaves from the user's own Gmail, never from the Jobify domain** (shared-domain reputation + ESP cold-email bans). Separate OAuth connection with `gmail.send` only (sensitive scope; never request it together with `gmail.readonly`, that makes the app restricted-tier); the one public `/api/gmail/callback` serves both flows by the signed state's `purpose`. `Reply-To` = Jobify address first, tagged `+a<application id>`, then the user's Gmail, so replies reach both; `inbox.receive` strips the tag and forces the match to that application (only if the user owns it). Guards: `confirm: true` required (explicit click, never automatic), plain text, header-injection checks, no self/Jobify recipients, `GMAIL_SEND_DAILY_LIMIT`=25 per 24 h, application must belong to the user. A "new reply" notification (link only, no body) goes to the user's real address via the inbox SMTP, only for mail matched to one of their applications | **External:** Google OAuth consent screen must list `gmail.send` and pass sensitive-scope verification (Testing mode until then: 100 users). **No-permission fallback (works before Google verification):** `ComposeEmail.jsx` also offers "Open in Gmail" (prefilled compose URL, `lib/mailDraft.js`) and "Copy"; the user presses Send themselves. Those can't set Reply-To, so they Cc the tagged Jobify address (checkbox, default on; only a Reply-all reaches it). Not yet: reading the user's Gmail replies, per-application "Email" shortcut in the card drawer, bounce/complaint auto-pause, sending-readiness checker (SPF/DKIM/DMARC) | M |

**Production inbox (live 2026-11-15, verified end to end):** Cloudflare Email Routing is enabled for the **subdomain** `mail.jingalala.work` only (the root domain has no mail records and was left alone); the zone catch-all rule is Active and sends to the Worker `jobify-inbox` (`infra/cloudflare/inbox-worker`, deployed with `--var INBOUND_URL=https://jobify-api.vercel.app/api/inbound/email`; email-only, `workers_dev=false`). The shared HMAC secret (`INBOUND_WEBHOOK_SECRET`) lives in the Worker's secrets and the `jobify-api` Vercel env, with `INBOX_DOMAIN=mail.jingalala.work`. Subdomain rules reject `*` patterns in the dashboard, so the zone catch-all is what covers `name.xxxx@mail.jingalala.work` and `name.xxxx+a<id>@...`. Not set up yet: `INBOX_SMTP_*` (so in-app replies and the "new reply" notification stay off), the Google OAuth consent screen branding (app name, privacy policy, homepage), and Clerk is still a development instance.

**Why 3b exists:** Gmail read access (`gmail.readonly`) is a Google *restricted* scope. Without paid annual CASA verification ($675–$5,400/yr, 4–12 wks) the OAuth app stays in Testing: 100 manually-added users, refresh tokens expire every 7 days. Phase 3 code is kept for when verification is affordable; the Jobify inbox needs no Google approval.

**Jobify inbox setup (one-time, developer):**
1. Add the domain to Cloudflare (free plan) → Email → Email Routing → enable for a subdomain such as `mail.yourdomain.com` (Cloudflare adds the MX/SPF records).
2. `cd infra/cloudflare/inbox-worker`, set `INBOUND_URL` in `wrangler.toml` to `https://<api host>/api/inbound/email`, then `npx wrangler deploy` and `npx wrangler secret put INBOUND_WEBHOOK_SECRET` (same value as the API `.env`).
3. Email Routing → Routes → **Catch-all** → action *Send to a Worker* → `jobify-inbox`.
4. API `.env`: `INBOX_DOMAIN=mail.yourdomain.com`, `INBOUND_WEBHOOK_SECRET=...`. Replies: `INBOX_SMTP_HOST/PORT/USERNAME/PASSWORD` from any SMTP provider (Brevo/Resend free tiers); verify `INBOX_DOMAIN` with that provider (SPF/DKIM) so replies aren't spam-foldered.
5. On the first live delivery, check the stored message's `sender_verified`: it depends on Cloudflare passing `Authentication-Results`/`ARC-Authentication-Results` headers. If they're absent, verification falls back to `None` (cards still move) — revisit before launch.

| **9. Contact lookup** ✅ 2026-11-10 (`src/jobify/services/contact_lookup.py`, `site_leaders.py`, `src/jobify/routers/contacts.py`, `tests/test_contact_lookup.py`, migration `7e5b3c9d1a24`; frontend `contactService.js`, `ContactFinder.jsx` in the Jobs drawer). `GET/POST /api/jobs/{id}/contacts`: POST charges `CREDIT_COSTS["contact_lookup"]`=5 once per (user, job), queues `src.tasks.find_job_contacts` on the worker; client polls GET. Refunded once when it fails, times out, or finds nobody. Sources: curated founders tables, then the company's own public leadership page (domain verified: homepage must name the company; SSRF-safe fetch, robots.txt honoured). Emails: on file / published, else max two pattern guesses labelled `guessed`, only for a named person on a domain with MX. **Do not wire the legacy `ContactFinder`/`email_intelligence` into customer routes**: it invents generic contacts, scrapes DuckDuckGo, harvests GitHub commit emails and SMTP-probes. Coverage is partial (curated data matched ~4.6% of companies); production needs `python -m src.cli founders-import` | Nothing is sent; "Draft in Chat" prefill not built | M |

| **10. Resume studio** ✅ 2026-11-10 (`src/jobify/services/tailoring/`, `src/jobify/services/resume_studio.py`, `src/jobify/routers/resume_studio.py`, `tests/test_tailoring_*.py`, `tests/test_resume_studio.py`, `scripts/tailoring_eval.py`, migration `8a2c4e6f1b37`; frontend `resumeService.js`, `ResumePage.jsx`, `ProfileEditor.jsx`, `ResumeDocument.jsx`). **Replaces the Chat screen** (`/app/chat` redirects to `/app/resume`; the chat backend, `chatService.js` and `ChatPage.jsx` remain but are unused). A tailored resume per job from one structured profile (`resume_profiles.data` = `Profile`; bootstraps from `CandidateProfile`). **The model drafts, code decides.** `pipeline.py`: read posting (plain-text fallback when the model finds no requirements) → match (resolved in code via aliases and evidence in the candidate's own bullets; the model is asked only about what code can't place; results carry quotes as evidence) → write (each bullet cites the profile bullet it came from; `emphasise`/`do_not_claim` lists steer the prompt). `grounding.py` then checks every line against the **profile only** (the posting never backs a claim): invented names/acronyms, vocabulary skills even in lowercase, figures (matched by context: 30% is not "30 bugs"), years ("N+ years" fine up to the candidate's total), degrees/credentials, plus weak support vs the source line. A bullet that adds a claim is **put back to its source bullet** (dropped if unsourced); a bad summary is rewritten once, then replaced by a fallback built from the profile. `intake.py` reads an uploaded resume into the profile and keeps only what the resume text supports (bullets snap back to the resume's own lines; skills in the text are added; warns when dated entries were missed). `revise.py` applies requested changes, never to certifications/languages, and discards any edit that adds a claim. Paid runs via `ResumeTask`: `resume_import` 5 / `resume_tailor` 10 / `resume_refine` 2 credits, charged up front, queued (`src.tasks.run_resume_task`), refunded once on failure/timeout/nothing produced/declined refine; no model configured = 503 before charging; max 2 active runs per user; user edits free + undoable. Model: `CHAT_PROVIDER=openrouter` with `OPENROUTER_API_KEY` (default `nvidia/nemotron-3.5-super-vl:free`, fallback `google/gemma-4-31b-it:free`); free tiers are rate-limited and may log prompts, so the UI says resume text goes to a third-party model. PDF = browser print of a `#resume-print-root` portal (no server Chromium). **Quality gate:** run `python -m scripts.tailoring_eval guard` (no model; labeled lines incl. a held-out set) and `python -m scripts.tailoring_eval run --repeat 2` (real model) before changing prompts, grounding or matching | **LinkedIn import (2026-11-15, free, no model):** `POST /api/me/resume-profile/import-linkedin` reads the user's own LinkedIn data-export ZIP (`src/jobify/services/linkedin_import.py`, `tests/test_linkedin_import.py`) into a profile *preview*; the client saves via PUT after review. LinkedIn sign-in only yields name/email/photo and profiles are never scraped, so this export is the only route. **Welcome flow (2026-11-15):** `/app/welcome` (`OnboardingPage.jsx`, `onboardingService.js`; `DashboardLayout` sends anyone who hasn't completed or skipped it there once). One-question screens: import (file / paste / LinkedIn ZIP) → stage → level → roles → where → priorities → blockers → done; answers go to `user_onboarding` via `GET/PUT /me/onboarding` (`services/onboarding.py`, migration `b7d2f4a6c8e1`, fixed choices only), and roles/locations/skills pre-fill the matching profile. `POST /me/resume-profile/import-text` reads pasted text. **The first successful AI resume read is free** (`start_task` cost 0 until one import is `done`; a free read that finds nothing ends `failed` and keeps the gift). Not built: aggregate reporting on the answers. Needs an OpenRouter key on the API and worker; cover letters, themes beyond two and "Draft in Chat" not built | L |

**Order and parallelism:** cross-cutting → 1 → 2 → {3, 4, 5} in any order → 7 → 6 once the LLM is decided. (Phase 8 cleanup/launch dropped from the MVP plan on 2026-11-05.) Gmail (3) has external lead time (Google project + consent screen), so start that setup on day one.

**Still open (ask, don't assume):** Chat LLM provider (user prefers free Hugging Face / Qwen / Kimi / MiniMax; Ollama available locally) · Jobify yearly prices and currency handling (USD only vs INR display) · owner of the Google Cloud and Dodo accounts (need test keys).

**Production target:** Jobify on Vercel (Clerk *production* instance on an owned domain) · slim API image without Playwright (scrapers in a separate worker image) · Celery worker + one beat · managed Postgres (backups/PITR) + Redis · Sentry + PostHog · secrets in the platform store · Flower and `/metrics` kept private.

**Production on GCP (decided 2026-11-09):** monorepo pushed to `github.com/devnoid1/Jobify` (public). One Compute Engine VM: nginx (`infra/gcp/nginx/jobify.conf`; static `jobify/dist`, `/api` proxy to `127.0.0.1:8000`, SSE path unbuffered, TLS via certbot webroot, security headers via `security-headers.conf` snippet on frontend locations only) + PM2 (`infra/gcp/ecosystem.config.js`: `jobify-api` uvicorn on loopback, `jobify-worker`, exactly one `jobify-beat`; logs `/var/log/jobify`, pm2-logrotate). Postgres = Cloud SQL; Redis local loopback or Memorystore. Bootstrap `infra/gcp/setup_vm.sh`, release `infra/gcp/deploy.sh` (deps → `npm run build` → `alembic upgrade head` → production import check → `pm2 reload` → `/readyz`). Render/Fly/Vercel configs remain as alternatives. Public repo: never commit personal data, scraped people data, or secrets.

**Production hardening (✅ 2026-11-09; keep these invariants):**
- **Startup refusal:** `src/production_checks.py` makes the API exit at import when `ENV=production` and a required/unsafe setting is wrong (Clerk issuer/azp/webhook secret, `TOKEN_ENCRYPTION_KEY`, https-only `CORS_ORIGINS`/`FRONTEND_URL`, Postgres URL, payment webhook secret for `BILLING_PROVIDER`, `INBOUND_WEBHOOK_SECRET` with `INBOX_DOMAIN`, no mock billing). Full template: `env.production.example`.
- **Route policy:** in production non-admins reach only `CUSTOMER_ROUTE_MODULES` (`src.jobify.*`, health, billing, auth) via `enforce_route_policy` in `src/auth/dependencies.py`; every legacy `main.py`/router endpoint is admin-only (404) unless `LEGACY_ROUTES_ENABLED=true`. New customer endpoints belong in `src/jobify/`. **Public paths return before this policy runs**, so a legacy route on the public allow-list is readable by anyone in production: `/api/startups-gallery/*` was one (its `/founders` served mined emails) and is now auth-only. Never put a data-returning legacy route in `is_public_path`.
- **Payment webhooks fail closed:** Dodo (`verify_dodo_signature`, Standard Webhooks via svix) and Stripe signatures are mandatory; unsigned events are accepted only when `ENV` is development/test and no secret is set. Never add a public route that changes plans/credits without a signature check.
- **HTTP hardening** (`src/api/hardening.py`, pure ASGI so SSE is untouched): security headers (+HSTS in prod), body cap (`MAX_REQUEST_BYTES`, inbound email larger), client `X-Trace-ID` validated (log injection). `/docs` + `/openapi.json` off in prod (`ENABLE_API_DOCS`); legacy `/api/auth/register|login` 404 in prod; `/metrics` `require_admin`.
- **Background engines:** the API lifespan starts the outreach follow-up/reply scheduler and the Godfather 24x7 daemon only when `settings.background_tasks_enabled` (`RUN_BACKGROUND_TASKS`; auto-off when `VERCEL` is set). Serverless instances never run them; on the split deploy (API on Vercel, worker on the GCP VM via `JOBIFY_ROLE=worker`) the Celery worker/beat own scheduled work.
- **Probes:** `/healthz` liveness (no I/O; Docker HEALTHCHECK), `/readyz` readiness (DB + Redis, booleans only; Render/Fly/compose health checks). `/health` is legacy, not a probe.
- **Observability** (`src/observability.py`): JSON logs on stdout in prod with `trace_id` on every line (API and Celery via `setup_logging` signal); `SENTRY_DSN` enables Sentry with `send_default_pii=False`.
- **Schema:** production schema comes only from `alembic upgrade head` as a release step (`render.yaml` preDeployCommand, `fly.toml` release_command, compose `migrate` service); `init_db()` skips create_all/ALTERs when `ENV=production`.
- **Image/deps:** `Dockerfile` is multi-stage, non-root, no Playwright/compiler/frontend; `.dockerignore` excludes `.env*`, `data/`, `config/profile.yml`. `requirements.txt` (API/worker, resolvable; FastAPI 0.146 / Starlette 1.x) · `requirements-scrapers.txt` (Playwright, JobSpy) · `requirements-dev.txt` (tests/lint/audit). Local envs built before this need `pip install -r requirements-dev.txt` in a fresh venv.
- **CI/CD** (README → CI/CD): `backend-ci.yml` = ruff (bug rules repo-wide + strict profiles), shellcheck + actionlint, release-gate pytest on Postgres, full suite, `alembic upgrade head` + `alembic check` + downgrade/upgrade, `pip-audit`, Docker build (non-root, no secrets), Jobify `npm run check` + `npm audit`; `ci-passed` is the single required check. `deploy.yml` runs after CI passes on `main` and deploys that exact SHA over SSH to a forced command (`infra/gcp/ci_deploy.sh`: `deploy <sha> | rollback | status` only), smoke-tests `PUBLIC_URL`, tags `prod-*`; `deploy.sh` auto-rolls back to `.deploy/previous` on any failure. Migrations are never reversed: keep them backward compatible. Dependabot weekly (pip, npm, actions).

---

**Performance (2026-11-11; measured on production, keep these invariants):**
- **Cold start:** Vercel serves `src/api/customer_app.py` (`infra/vercel-api/index.py`), not `main.py`: only the routers non-admins can reach (`CUSTOMER_ROUTE_MODULES` + ops). Importing `main` took ~15 s on a laptop (2,389 modules), the customer app ~3.8 s (1,088). `JOBIFY_FULL_APP=1` serves the whole of `main.py` again (legacy/admin). `tests/test_customer_app.py` keeps the route sets in step and fails if a legacy module (`job_processor`, `copilot`, `bs4`, `svix`...) creeps back into the import graph. Heavy imports used by one route (svix, the contact page-fetcher) are imported inside the function.
- **GET /jobs:** it used to load 2,000 full job rows per request (descriptions are ~2 KB each; 13.8 s vs 1.3 s without them, from a far-away client) only to score them in Python (83 ms). Now: `jobs.skill_keys` (migration `9c3d5f7a2b48`) holds the skills derived from the posting at ingest (`job_facets.py`, filled by `JobRecord.to_row`, the catalog refresh and `python -m src.cli backfill-skill-keys`), the scan reads light columns only (`jobs.light_columns()`), the ranked ids are cached per user/profile/filters/catalog version (`rank_cache.py`, `JOBS_RANK_CACHE_SECONDS`, bumped after every refresh), and the list items omit `description`/`responsibilities` (the drawer calls `GET /jobs/{id}`). A job with no tags and NULL `skill_keys` scores as "no skills known", so run the backfill after any bulk insert that bypasses `to_row`.
- **Frontend load:** `lib/requestCache.js` is a stale-while-revalidate cache (shared in-flight requests, instant repaint, `invalidate()` after writes, cleared on sign-out) used by `jobService`/`profileService`. Clerk (~350 KB + ~600 KB of CDN scripts) mounts only via `components/ClerkGate.jsx` on `/app`, `/signin`, `/signup`, `/plans`, `/checkout` and for a returning signed-in user (`jobify:signed-in` hint); everything else reads auth through `lib/auth.jsx`. New code must not import `@clerk/react` outside `ClerkRoot`, `AccountButton`, `SignInPage`. `vite.config.ts` splits `vendor-clerk`/`vendor-react`/`vendor-motion`; the entry chunk was 647 KB, now ~95 KB. Landing sections below the hero are `deferred()` (`components/deferred.jsx`) with their measured heights. Jobs is infinite scroll in chunks of 40 with a windowed list (`hooks/useWindow.js`): **rows must keep one fixed height** (`ROW=60`, `CARD=124`; cells are fixed-height wrappers), or the scrollbar jumps. `app/prefetch.js` warms route chunks and the first Jobs page before the screen mounts.
- **Measure, don't guess:** the Chrome performance API in a signed-in tab (resource timings, `Clerk.session.getToken()` + `fetch`) found each of these; a hidden tab reports a fake multi-second first paint (check `visibility-state`).

**Founder data and logos (2026-11-09):**
- The scraped founder datasets are a core asset and must be preserved byte-for-byte: `src/vc_intelligence/batch_data_catalog.py`, `enrich_50_founders.py`, the seed founders in `src/vc_intelligence/scrapers/*`, and `data/startups_*_founders.{csv,json}`. Never delete or "anonymize" them (a Copilot pass did; it was reverted).
- Company logos: `python -m src.vc_intelligence.logo_scraper` scrapes every company the founder importer loads (JSON-LD logo > apple-touch-icon > icon/SVG > og:image, each verified as an image; Google favicon fallback) into `data/company_logos.json` (resumable, atomic saves). `founders-import` copies them to `portfolio_companies.logo_url` (migration `5b8e2f4c1d6a`); `GET /api/founders` returns `logo`; `Avatar src` renders it with an initials fallback. CSP `img-src` allows `https:` for these.
- Copilot cleanup kept: no hardcoded candidate data (resume generator, Workday tailor, matcher, referral engine, API defaults); agents fall back to empty `config/*.example.yml`; sidekick HTTP API unmounted from `main.py` (engines remain).

**Testing rules (2026-11-09):**
- `tests/conftest.py` points `DATABASE_URL` at a throwaway SQLite file before any `src` import (unless the env already sets it; CI sets Postgres) and creates the schema once per session. Tests must never read or write the developer's database or `data/`/`config/` personal files.
- Tests that call per-user endpoints use `clerk_auth` and create rows owned by that user; anonymous calls only work for legacy single-tenant routes.
- No personal data in code or tests: ATS integrations read the candidate's identity from env (`src/candidate_identity.py`) and the profile from `config/profile.yml`; missing facts stay empty, never placeholders. Tests use `candidate@example.com`.
- SQLite does not enforce `String(n)`; Postgres does. Insert paths for provider/free-text data use `fit_to_columns()` (src/models.py).

## 10. Gotchas

- `401 Invalid Clerk token`: wrong `CLERK_ISSUER`/JWKS, or a dev/prod Clerk instance mismatch between Jobify and the API.
- 401 after about a minute: the client cached the Clerk token. Call `getToken()` on every request.
- `/signin` blank on Vercel: `VITE_CLERK_PUBLISHABLE_KEY` wasn't set at build time. Set it and redeploy.
- Works on SQLite but fails on Postgres: develop against compose Postgres; SQLite is lax about types and JSON.
- Celery tasks never run: worker/beat not started, or wrong `REDIS_URL`.
- Chat replies empty with a qwen3/thinking model: reasoning consumed `max_tokens`. Disable thinking for that provider (`reasoning_effort: none` on Ollama).
- Local Ollama on CPU is slow (qwen3:8b ≈ 10–30 s to first token here). Use `qwen3:1.7b` for quick dev loops.
- LLM calls fail in production: there's no Ollama on PaaS, so set `GEMINI_API_KEY` plus a fallback.
- Root `.gitignore` has Python `lib/`; `!jobify/src/lib/` re-includes Jobify's lib. Check `git status --ignored jobify` after adding Jobify folders.
- Importing `main` runs a `startups_gallery` seed insert against `DATABASE_URL` (noisy SQL errors on import). Pre-existing; isolate tests with `dependency_overrides[get_db]`.
- PowerShell 5.1 `Get-Content` misreads UTF-8 (em-dashes print as `â€”`). Pass `-Encoding utf8`; the files themselves are fine.
- `main.py` is 6.6k lines. Search it with `Grep`; don't read it whole. Splitting it into routers is a planned refactor, so don't do it ad hoc.
