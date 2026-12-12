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
