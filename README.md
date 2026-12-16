# Job Finder + Jobify

Job-search intelligence platform. **Job Finder** (this repo root) is the FastAPI backend: job discovery and scoring, application tracking, outreach drafting, startup/VC research, and a target-company agent layer. **Jobify** (`jobify/`) is the new customer-facing React frontend being taken to an MVP on top of it.

Human-in-the-loop by design: the system drafts, scores, and tracks. It never auto-applies, auto-sends email, or posts to social platforms without explicit approval.

> **Docs policy:** the repo has two top-level docs: this `README.md` (humans: what it is, how to run it) and [`CLAUDE.md`](./CLAUDE.md) (agents and contributors: rules, architecture, current state, MVP plan). The frontend keeps two reference files of its own in `jobify/`: [`jobify/README.md`](./jobify/README.md) (frontend and integration guide) and [`jobify/docs/design-system/README.md`](./jobify/docs/design-system/README.md) (colour, type, components). Don't add more Markdown docs; extend one of these or put rationale in module docstrings.

## Layout

```text
job-finder/
├── main.py              FastAPI app (≈6.6k lines, ≈170 routes) + router composition
├── src/                 Backend: models, auth, routers, services, scrapers, agents
│   ├── jobify/          the product API: routers/ (one per screen) + services/ (business logic)
│   ├── api/             contract.py (envelope, paginate, scoped) + routers/ (ops, agents, auth, billing, legacy)
│   ├── services/        shared services (credits, billing, catalog runs, email classifier) + legacy
│   ├── agents/          core agents 1-15 + orchestrator.py
│   ├── experimental/    agents 16-26 + their services (unwired; audit before use)
│   ├── auth/            Supabase Auth (JWKS) + legacy HS256 JWT verification
│   ├── job_sources/     the one job-fetch entry point: 52 sources (31 keyless), concurrent, deduped (`python -m src.job_sources --list`)
│   ├── company_sources/ registries/ (curated company lists) + miners/ (careers/contact miners)
│   ├── models.py        SQLAlchemy models    database.py  engine/session
│   ├── tasks.py         Celery tasks         cli.py       NEXUS CLI
│   └── config.py        Pydantic settings (reads .env)
├── jobify/              Customer-facing frontend (website + product): React 19, Vite 8, Tailwind 4, React Router 7, Supabase Auth. See "Frontend" below
├── config/              safe profile and target-company examples; personal configs are local-only
├── data/                local-only resume, tracker, pipeline, and agent state
├── alembic/             migrations: baseline + one revision per Jobify phase
├── tests/               pytest suite (≈130 test files)
├── scripts/             one-off and ops scripts; dev/ has start.sh (API + Celery + Flower)
├── infra/               cloudflare/ (inbox worker), n8n/ (workflows), synology/ (NAS deploy)
├── docker/              per-service Dockerfiles used by docker-compose
├── docker-compose*.yml  Dockerfile  Procfile  render.yaml  fly.toml
└── README.md  CLAUDE.md
```

The public snapshot omits personal job-search files, scraped founder datasets, retired UIs, and the interview HUD. Copy the example YAML files to their non-example names for local configuration; never commit personal data.

## Frontend (`jobify/`)

| | |
|---|---|
| Stack | React 19, Vite 8, Tailwind CSS 4, React Router 7, Supabase Auth (`@supabase/supabase-js`), Motion, Lucide. Node 22 |
| Public site | `/` `/about` `/pricing` `/contact` `/support` `/terms` `/privacy` `/refund` `/delivery`: pre-rendered to static HTML at build time (own title, description, canonical, JSON-LD, sitemap) so they read without JavaScript |
| Product | `/signin`, `/plans` and `/checkout`, then `/app/{resume,jobs,applications,founders,portfolio}` (signed in) and `/demo/*` (same screens with sample data, no login, never calls the API) |
| Look | One design system, "Paper & Moss": warm paper, moss-green action colour, lime emphasis, forest-green bands, pill controls. Bricolage Grotesque (display) and Poppins (everything else), both self-hosted in `jobify/public/fonts`. Tokens in `src/styles/globals.css`; reference in [`jobify/docs/design-system/README.md`](./jobify/docs/design-system/README.md) |
| Facts about the business | `src/data/business.js` (identity, policy numbers), `plans.js` (prices, credits), `legal.js` (policy text), `seo.js` (page metadata). Design work never edits their wording or values |
| Compliance | `npm run compliance` checks every public page for what Razorpay, Cashfree and Dodo review (real pages, policies, prices, no invented reviews or logos, no free-plan or refund-promise wording, identity facts, MX record). Business facts that only the owner can supply are reported as "to do", never invented |
| Deploy | Vercel builds from the repository root (`vercel.json`, mirrored in `jobify/vercel.json`; a test keeps them in sync). Security headers and a report-only CSP are set there |

The frontend's architecture, routes, services seam, build and pre-render details and launch checklist are in [`jobify/README.md`](./jobify/README.md).

## Run locally

**Backend** (Python 3.11+)

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy env.example .env                  # SQLite + mock providers work with zero keys
python -m alembic upgrade head         # existing create_all DB: run `alembic stamp head` once first
python -m uvicorn main:app --reload --port 8000
```

API docs at http://localhost:8000/docs, health check at `/api/health`.

The full stack (Postgres, Redis, API, Celery worker/beat/flower, Ollama) runs with `docker compose up --build`.

**Jobify frontend** (Node 22; everything below runs inside `jobify/`, the repository root is the backend)

```bash
cd jobify
npm install
copy env.example .env.local            # macOS/Linux: cp .env.example .env.local ; set VITE_SUPABASE_URL + VITE_SUPABASE_ANON_KEY
npm run dev                            # http://localhost:3000
npm run typecheck                      # tsc --noEmit
npm test                               # node --test scripts/help-widget.test.mjs
npm run build                          # vite build + static pre-render of the public pages
npm run check                          # typecheck + tests + build + compliance checker (the pre-merge gate)
npm run compliance                     # strict compliance run: lists business facts still missing in src/data/business.js
```

`/demo/*` works with no login and mock data. `/app/*` needs a signed-in session (Supabase Auth). To point Jobify at the local API, set `VITE_API_BASE_URL=http://localhost:8000/api` (the backend CORS default already allows `:3000`). Leave it empty to stay on mocks.

Frontend environment variables (only `VITE_*` reach the browser; baked in at build time, so a change needs a redeploy): `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_AUTH_PROVIDERS` (default `google`), `VITE_API_BASE_URL`, `VITE_POSTHOG_KEY` / `VITE_POSTHOG_HOST`, `VITE_NEWSLETTER_ENDPOINT`, `VITE_SUPPORT_EMAIL`, `VITE_PAYMENTS_LIVE`. They are read only in `jobify/src/config/env.js`.

**Background jobs** (need Redis)

```bash
celery -A src.tasks worker --loglevel=info
celery -A src.tasks beat --loglevel=info      # exactly one beat, anywhere
python -m src.tasks catalog                   # trigger a job-catalog refresh now
```

Beat refreshes the shared job catalog twice a day (`CATALOG_REFRESH_HOURS_UTC`, default 08:00 and 20:00 IST; searches from `CATALOG_QUERIES`), syncs Gmail hourly, and marks stale applications ghosted daily. No scheduled task sends email. Admins can see refresh history and a `stale` flag at `GET /api/admin/catalog-runs`.

## Use it for your own job search

1. Put your resume in `data/resume.txt` and your profile (target roles, stack, comp, location) in `config/profile.yml`. Both are git-ignored personal data.
2. Add job URLs or descriptions to `data/pipeline.md` (or paste them to Claude Code) and run `/nexus pipeline`. Each job gets a 0–100 fit score with the matching resume lines and gaps; 65+ is worth applying, below 50 is never recommended.
3. Tailored resumes reorder and reword only what is already in your resume. Nothing is invented, and nothing is submitted or sent for you.

Agents and CLI for the same flow:

```bash
python -m src.agents.orchestrator --stage daily          # signal → ATS → fit → schedule → tailor → contacts → drafts
python -m src.agents.orchestrator --stage interview-prep --company "Company"
python -m src.agents.orchestrator --stage negotiate-counter --company "Company" --offer 22
python -m src.cli tracker | verify | drafts | scan "<query>"
```

Output is written to `data/` (for example `data/agent_run_report.md`) for review. The full `/nexus` command list is in [`CLAUDE.md` §2](./CLAUDE.md).

## Fetch India non-tech jobs

```bash
python -m scripts.fetch_nontech_jobs --list-sources
python -m scripts.fetch_nontech_jobs
python -m scripts.fetch_nontech_jobs --sector healthcare
python -m scripts.fetch_nontech_jobs --sector ai_governance --source specialty_boards --market all --max-age-days 45
python -m scripts.fetch_nontech_jobs --source specialty_boards --market US --sector healthcare_pharma
python -m scripts.fetch_nontech_jobs --source jooble_in --query "staff nurse" --query "pharmacist"
```

Runs are read-only by default and print JSON with listings, source status, and rejection counts.
`--apply` inserts accepted records through the existing catalog writer using the configured database.
Select the target database before applying. Select credentialed sources explicitly after confirming
that your account permits the intended use. An API dry run can still consume provider credits.

The default run checks the reviewed India SmartRecruiters boards and sweeps the existing Greenhouse,
Lever, and Ashby board adapters once each. The targeted India boards include Intuitive,
Dr. Reddy's Laboratories, Iterative Health, Precision Medicine Group, Capco, and AlphaSense India.
Use `--market all` for the reviewed specialty expansion into the US, UK, Australia, Spain, and
Portugal. International listings must name an eligible location in the employer feed. The
SmartRecruiters crawler checks each posting's current visibility, location, and identity. The job
title must pass the shared occupation rules, and every listing must have a usable URL and a source
date in the selected window. Greenhouse supplies an update date. Jooble supplies a
listing update date. These timestamps describe source freshness.

| Source | Existing adapter and access |
|---|---|
| Reviewed SmartRecruiters | `reviewed_smartrecruiters` uses the public employer list and detail endpoints. [Posting API](https://developers.smartrecruiters.com/docs/endpoints) |
| Greenhouse, Lever, Ashby | `greenhouse`, `lever`, `ashby` use public employer-specific job board APIs. [Greenhouse](https://docs.greenhouse.io/job-board.html), [Lever](https://github.com/lever/postings-api), [Ashby](https://developers.ashbyhq.com/docs/public-job-posting-api) |
| Workable, Recruitee, Teamtailor | `workable`, `recruitee`, `teamtailor` are opt-in employer feeds. Recruitee has announced that the current JSON endpoint will require employer tokens from 10 February 2027. [Workable](https://help.workable.com/hc/en-us/articles/115012771647-Using-the-Workable-API-to-create-a-careers-page), [Recruitee](https://docs.recruitee.com/reference/authentication-1), [Teamtailor](https://support.teamtailor.com/en/articles/2492019/rss-feed) |
| Jooble India | `jooble_in` uses the India search API with `JOOBLE_IN_API_KEY`. [Jooble India](https://in.jooble.org/api/about) |
| JobDataAPI, Fantastic.jobs, TheirStack | `jobdataapi`, `fantastic_jobs`, `theirstack` are opt-in with the existing account settings and request quotas. [JobDataAPI](https://jobdataapi.com/c/jobs-api-endpoint-documentation/), [Fantastic.jobs](https://developer.fantastic.jobs/documentation/endpoints/new-jobs), [TheirStack](https://theirstack.com/en/docs/api-reference/jobs/search_jobs_v1) |
| Personio, ReliefWeb, Careerjet | Additional candidates for employer feeds, humanitarian and NGO listings, and publisher search respectively. Personio requires an employer-enabled XML feed. ReliefWeb requires an approved app name. Careerjet's publisher API requires an account and user request context. [Personio](https://support.personio.de/hc/en-us/articles/207576365-Integrate-jobs-from-Personio-into-your-website-via-XML), [ReliefWeb](https://apidoc.reliefweb.int/), [Careerjet](https://www.careerjet.com/partners/api/) |
| National Career Service, Foundit, TeamLease, Quikr | Government materials document partner integrations. Request a feed agreement for ingestion. [Ministry of Labour and Employment](https://www.dge.gov.in/sites/default/files/2025-05/420_e.pdf) |
| Naukri, Apna, WorkIndia | Public job search ingestion access is unverified. Confirm partner feed availability directly. [Naukri](https://www.naukri.com/recruit/learning-center/guides/job-posting), [Apna](https://employer-help-centre.apna.co/support/solutions/articles/1060000120707-how-do-i-post-a-job-with-credits-), [WorkIndia](https://www.workindia.in/) |
| LinkedIn, Indeed, Google for Jobs | LinkedIn Job Posting and Indeed Job Sync are publishing tools. Google JobPosting markup makes employer pages eligible for Google Search. [LinkedIn](https://learn.microsoft.com/en-us/linkedin/talent/job-postings/api/sync-job-postings), [Indeed](https://docs.indeed.com/job-sync-api/), [Google](https://developers.google.com/search/docs/appearance/structured-data/job-posting) |

`--list-sources` includes the rest of the installed registry, such as regional or tech-specific
boards and scrape-tier adapters, with their availability for this command. Employer-specific
board slugs live in `src/job_sources/ats_boards.yml`, the Greenhouse and Lever crawler
registry, the reviewed non-tech employer directory, and `src/job_sources/nontech.py`.

The Google VM's existing `src.tasks.crawl_nontech_catalog` run picks up these feeds at
10:15 and 22:15 IST (04:45 and 16:45 UTC). It uses a 45-day source-date window on the focused
Greenhouse and Ashby boards and the regular 30-day discovery window on SmartRecruiters. The VM
runs all approved specialty markets and records per-board listing, match, and insert counts. It
updates closures from successful nonempty complete board snapshots and explicit SmartRecruiters
closure checks, then refreshes the catalog cache when records change.

## Non-tech catalog design

The product target is **more than 10,000 distinct, active, verified non-tech listings**, with
India and international counts visible separately. The first production run of the original feed
set saw 64 listings and inserted seven. Three came from the targeted Greenhouse boards and four
from the existing SmartRecruiters crawl. A repeat listing is an observation and should update
freshness without creating a new job. The expanded dry run on December 16, 2026 found 122 distinct
eligible listings, including 56 healthcare and five AI governance. Those figures describe one
batch and exclude unrelated jobs already in the catalog.

The read-only production audit on December 16 found **21,030** non-tech rows without an expiry
flag. **18,501** had a source date within 45 days, including **2,723** with an India location
match. The recent set included **2,618 distinct direct ATS URLs** across Greenhouse, Lever,
Ashby and SmartRecruiters. These are database and URL counts. A public inventory claim needs
confirmation that the postings are still open, eligible in the displayed market, and distinct
across sources. The snapshot also exposes a practical acquisition gap in India.

### Functional requirements

1. Register employer ATS boards, permitted employer feeds, government and licensed partner
   feeds. Record source owner, retrieval policy, content reuse rights, endpoints, markets,
   expected freshness, request budget, credential reference, and evidence from an initial sample.
   Keep source acceptance and live enablement separate so unverified sources cannot publish.
2. Discover, intake, classify, and verify vacancies. Retain the original requisition ID and source
   URL plus occupation and confidence, work location, work mode, publication date if supplied,
   last successfully seen time, closure evidence, and any published eligibility restrictions.
   Represent remote eligibility by market. Never infer visa sponsorship from the work location.
3. Deduplicate before publication. Resolve employers against their corporate domains and ATS
   identifiers. Deduplicate by employer requisition ID or canonical apply URL first. Use
   normalized title, employer, location, and posting similarities only to propose cross-feed
   merges. Preserve separate requisitions with similar titles and keep provenance for each source.
4. Reconcile lifecycle. Apply provider closures immediately. Treat a missing role as a closure
   only after a complete, healthy snapshot or a permitted posting-level check. Use feed-specific
   verification TTLs so a stale source cannot indefinitely contribute to the verified total.
   Record reposts, closures, source changes, and the reason for every rejection.
5. Publish market and occupation filters, fresh verified postings, and an accurate catalog count.
   Treat role classification separately from industry, so a healthcare employer's software job
   stays in tech and an accountant at a software firm can be found in non-tech.
6. Add decision-maker enrichment as a separate queue after job verification. Link verified
   employer, business unit, function, geography, public professional title and source URL.
   Record role relevance and evidence date. Distinguish a confirmed posting owner from a likely
   functional leader. Use a shared organization/person model for founders, tech and non-tech
   contacts, send ambiguous matches to review, and keep enrichment failures off the posting path.

### Flow and data model

```mermaid
flowchart LR
    A[Approved source registry] --> B[Celery crawl frontier]
    B --> C[Per-source budget and fetch workers]
    C --> D[Normalize and verify]
    D --> E[Canonicalize vacancies and retain provenance]
    E --> F[Shared catalog and search facets]
    E --> G[Source and catalog metrics]
    F --> H[Decision-maker enrichment queue]
```

Start with the Google VM's Celery beat and workers, Redis for leases and budgets, and PostgreSQL
for durability. Add separate intake and verification queues when the existing worker shows queue
lag. Run adapters in independent tasks keyed by source and snapshot so a bad feed cannot stall
the refresh. Move worker pools independently to additional VMs only after profiling CPU,
database writes and network time. Bulk write with conflict-safe keys and acknowledge work only
after the resulting records and run statistics commit.

| Proposed record | Durable identity and purpose |
|---|---|
| Source and crawl state | Source ID plus board ID, provider, rights, quota, cursor/checkpoint, lease and next due time |
| Run and source report | Run ID plus source ID and market, with listed, accepted, new, duplicate, updated, reopened, expired, rejected and error counts |
| Source posting and observation | Provider, board and external ID with parsed fields, evidence timestamps, status, canonical link and content checksum |
| Canonical job and source links | Requisition identity plus posting provenance, market eligibility, occupation, last verified timestamp and publication state |
| Organization and person evidence | Employer domain or registry ID, public professional source, function, market, evidence age and review status |

### Efficiency, reliability and quality targets

- Use a distributed **token bucket** and a crawl frontier partitioned by provider and host.
  Deduplicate queued tasks by source and snapshot, fetch each board once across markets and
  filter in memory, and use conditional requests and change feeds where supported. Prioritize
  high-change sources by observed new jobs per request. Share provider budgets with detail checks.
- Honor `Retry-After`, back off with jitter on transient failures, and pause a blocked or
  unauthorized source for review. Add compliant source diversity, approved partner feeds, and
  renewal of expiring credentials to reduce dependencies. Chai aur Code's video calls out
  idempotency and global rate limits, the parts useful to this crawl design.
  [Chai aur Code on idempotency and global rate limits](https://www.youtube.com/watch?v=Y9VrScEzsb8&t=1522s)
- Initial service objectives are 95% of high-priority boards checked within six hours, 95% of
  explicit closures removed within 24 hours, fewer than 1% confirmed duplicates in audited
  samples, and at least 98% occupation precision in sampled published rows. Track precision by
  market, sector and provider. Leave uncertain results unclassified while collecting review data.
- Track request latency, queue lag, database cost, cost per new verified job, and alerts for
  unexpected yield changes or a source exceeding 35% of published supply. Report numbers by
  sector and market so a large international feed cannot obscure weak India coverage.
- Apply bounded retries, dead-letter queues, replayable checkpoints, and idempotent writes.
  Keep restricted source payloads out of logs, scope credentials to their adapter, and retain
  raw data only where the source agreement permits. Store display fields separately from raw
  evidence, and leave contact enrichment disabled for feeds with incompatible usage rights.

### Supply strategy and launch gate

| Track | Acquisition approach |
|---|---|
| India healthcare | Prioritize hospital chains, diagnostic groups, CROs, pharma and medical-device employers. Verify Dr. Reddy's and Precision Medicine Group through their ATS. Pursue employer or staffing agreements for Fortis, Manipal, Apollo, Narayana Health, pharmacy boards, and allied-health networks. [Fortis careers](https://fa-ermg-saasfaprod1.fa.ocs.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/jobs) |
| International healthcare | Run verified employer sources first, then evaluate UK NHS publishing feeds with permission, licensed staffing feeds, and geography-specific public employment APIs. Separate location, local licensing requirements, and sponsor evidence. [NHS Jobs integration](https://www.nhsbsa.nhs.uk/cy/node/11608) |
| AI governance | Target policy, assurance, responsible AI, compliance, model risk, standards and independent validation at banks, insurers, consultancies, public bodies, and research groups. Track governance seats separately from AI engineering and audit the boundary on mixed titles. |
| Other non-tech | Build equally deliberate batches for hospitality, manufacturing, BFSI, construction, distribution, retail, education, trades, and NGOs. Seek employer/public partner feeds through National Career Service, staffing providers, and documented ATS APIs. [India Ministry of Labour on NCS partnerships](https://www.labour.gov.in/static/uploads/2025/06/9029d7a0a5ddd7e4e3f3028d97f92620.pdf#page=29) |
| Discovery across markets | Discover official employer boards via verified employer registries, allowed search APIs, job sitemap and structured markup where permitted, and publisher outreach. Keep Google JobPosting markup and employer feed acquisition as distinct integrations. [Google JobPosting documentation](https://developers.google.com/search/docs/appearance/structured-data/job-posting) |

One **planning scenario** is 600 India employer boards averaging 12 in-scope posts, 350
international boards averaging 14, and 3,500 candidates from approved feeds. At 70% verified,
distinct retention after closure cleanup and overlap, 15,600 candidate listings yield roughly
10,900 active jobs. Measure these assumptions on batches of 25 to 50 boards. Start with
underrepresented India sectors before adding volume from international boards. The durable store,
provider-specific budgets and versioned taxonomy must support both bulk backfills and incremental
updates. There is no assumption that any source currently has the projected yield.

Roll out in order. First, expand and measure direct sources with closure checks. Second, add
the durable frontier and per-market catalog metrics, then pilot licensed feeds and cross-provider
deduplication. Third, backfill prioritized markets and validate freshness, coverage, duplication,
and conversion. Run decision-maker enrichment behind the verified-job queue once intake is stable.

Publish a **10,000+ active non-tech jobs** claim only after 14 consecutive days of current
verification above the threshold, with country counts and a timestamp alongside it. Until then,
market the jobs already verified in each sector. Track first relevant role found, apply-link clicks,
and signup conversion per sector and market so catalog growth can be measured against its purpose.

## Deploy on GCP (one VM: nginx + PM2)

Production runs frontend and backend on one Compute Engine VM (Ubuntu 24.04): **nginx** serves the
built Jobify app and proxies `/api` to the FastAPI app; **PM2** runs and restarts the API, the
Celery worker and exactly one Celery beat, and captures their logs. Use **Cloud SQL (Postgres)**
for the database; Redis runs locally on the VM (or use Memorystore).

```bash
# 1. VM: e2-standard-2+, Ubuntu 24.04, allow HTTP/HTTPS; point your domain's A record at it.
# 2. CI key (on your machine): ssh-keygen -t ed25519 -N "" -C github-actions -f jobify_ci
# 3. Bootstrap (Python 3.12, Node 22, nginx, certbot, PM2 + logrotate, Redis, firewall). The repo
#    is private: the first run prints the VM's read-only deploy key; add it under GitHub ->
#    Settings -> Deploy keys and run it again.
sudo bash infra/gcp/setup_vm.sh git@github.com:devnoid1/Jobify.git app.your-domain.com "$(cat jobify_ci.pub)"
# 4. Secrets: fill /opt/jobify/.env (template: .env.production.example) and
#    /opt/jobify/jobify/.env.production (template: jobify/.env.production.example).
# 5. First deploy by hand: deps -> frontend build -> migrations -> PM2 reload -> /readyz
sudo -u jobify bash /opt/jobify/infra/gcp/deploy.sh
```

Operate with `pm2 status`, `pm2 logs jobify-api`, `pm2 monit`; logs also land in `/var/log/jobify/`
(rotated by `pm2-logrotate`, 14 kept). Health: `https://app.your-domain.com/readyz`.
The API refuses to start in production if a required setting is missing and prints which one.

### Rocket Apply

Set `APPLY_BROWSER_ENABLED=true` on the API and the worker. Deploy the database migration
and workers before rebuilding the web app with `VITE_AUTO_APPLY=true`. The worker needs the
pinned Playwright package, Chromium and its Ubuntu runtime libraries. On a new Ubuntu worker,
run `sudo /opt/jobify/.venv/bin/python -m playwright install-deps chromium` after installing
Playwright. The deployment script installs and starts Chromium as the application user.

The main worker consumes `celery,apply`. Each application message contains only a draft ID
and the version of its committed state. The reader takes a lease, then hands a complete form
to the sender or waits for missing answers. One beat instance relays pending messages every
two minutes once they are three minutes old. A crashed reader gets one more attempt.
The relay never retries an in-progress submission.
After ten minutes without progress a send is marked unverified and the reservation released.
Check the employer receipt before following up on an uncertain delivery.

Configure the inbox domain and SMTP on the worker for immediate candidate notifications.
If only the API has SMTP, opening Jobs, Apply or the draft requests the outstanding notification
for the signed-in owner. Delivery is best effort. The application record remains authoritative.
Workday also requires the inbound mailbox and the same portal encryption key on both services.

### CI/CD

| Workflow | When | What |
|---|---|---|
| `CI` (`.github/workflows/backend-ci.yml`) | every PR, push to `main`, merge queue | lint (ruff, shellcheck, actionlint), Postgres release-gate tests, full suite, migrations up/check/down, pip-audit, Docker image checks, Jobify build + `npm audit`; `ci-passed` sums them up |
| `Deploy` (`deploy.yml`) | after `CI` passes on `main`; or by hand | SSH to the VM and deploy **that exact commit**, smoke-test `PUBLIC_URL`, tag `prod-<date>-<sha>` |
| `Security & Secret Scan` | PRs and `main` | TruffleHog verified-secret scan |
| Dependabot | weekly | grouped pip / npm / Actions updates, vetted by CI |

Deploy safety: one deploy at a time; a run whose commit is no longer the tip of `main` skips
itself (the newer commit deploys); `deploy.sh` redeploys the previous commit if any step or
`/readyz` fails, and the workflow rolls back if the public smoke test fails. The CI key can only
run `deploy <sha> | rollback | status` (forced command `infra/gcp/ci_deploy.sh`), never a shell.
Roll back by hand: Actions -> Deploy -> Run workflow with an older `prod-*` tag. Migrations are
not reversed, so keep them backward compatible (expand, deploy, then contract).

One-time GitHub setup (repo owner): secrets `DEPLOY_HOST`, `DEPLOY_SSH_KEY` (contents of
`jobify_ci`), `DEPLOY_KNOWN_HOSTS` (`ssh-keyscan -t ed25519 <host>`); variables `PUBLIC_URL`
(and `DEPLOY_USER` if not `jobify`). Until `DEPLOY_HOST` exists, `Deploy` skips with a notice.
Protect `main`: require PRs and the `ci-passed` check.


## Checks

```bash
python -m pytest
python -m compileall src main.py
cd jobify && npm run check
```

## Status

**Not production-ready yet.** Every API route requires a login token unless it is on an explicit public allow-list, and every Jobify query is filtered to the signed-in user.

| Jobify feature | State |
|---|---|
| Jobs, Applications, Founders, Portfolio | Live on the API |
| Jobify inbox (per-user forwarding address) | Live; needs Cloudflare Email Routing set up |
| Gmail sync | Code done; needs a Google OAuth client (restricted scope, verification cost) |
| Chat | Live with streaming; LLM provider not chosen yet (echo stub by default; OpenRouter, Ollama and HF supported) |
| Payments (Dodo) | Not started; checkout page is still a simulation |
| Deploy | `render.yaml`, `fly.toml` and `docker-compose.prod.yml` run the API, a Celery worker and one beat |

The gap list and the MVP plan are in [`CLAUDE.md` → Production MVP](./CLAUDE.md#production-mvp-jobify).

## Security

- Never commit secrets. `.env*` is git-ignored; use platform secret stores in deployment.
- Treat `config/`, `data/`, and logs as personal data. `config/profile.yml` and `data/resume*.txt` are git-ignored; keep them that way.
- `AUTO_SEND_EMAILS=false` is the default and must stay that way. Nothing on the beat schedule may send email (enforced by `tests/test_catalog_refresh.py`).
- Only `VITE_*` variables reach the browser. Never put a secret in one.
