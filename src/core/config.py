import os

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator, model_validator
from typing import List, Optional

class Settings(BaseSettings):
    # Pydantic v2 settings configuration
    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
        extra="allow",
    )
    # AI - Gemini
    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-2.0-flash"

    # AI - Ollama (local LLM)
    ollama_model: str = "qwen2.5-coder:7b"
    ollama_keep_alive: str = "5m"
    
    # Google Sheets
    google_sheet_title: Optional[str] = None
    google_sheet_id: Optional[str] = None
    google_sheet_worksheet: Optional[str] = None
    
    # Job APIs
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    adzuna_country: str = "in"  # Adzuna country endpoint (in, gb, us, de, ...)
    reed_api_key: Optional[str] = None              # reed.co.uk/developers
    jooble_api_key: Optional[str] = None            # jooble.org/api/about
    jooble_host: str = "jooble.org"                # keys are per country site, e.g. in.jooble.org
    jooble_in_api_key: Optional[str] = None         # in.jooble.org/api/about: a second source for India jobs
    findwork_api_key: Optional[str] = None          # findwork.dev/developers
    careeronestop_user_id: Optional[str] = None     # careeronestop.org/Developers
    careeronestop_api_token: Optional[str] = None
    rapidapi_key: Optional[str] = None              # JSearch on RapidAPI
    theirstack_api_key: Optional[str] = None        # theirstack.com (each job costs a credit)
    theirstack_max_results: int = 25
    france_travail_client_id: Optional[str] = None  # francetravail.io
    france_travail_client_secret: Optional[str] = None

    # Job sources (src/job_sources). Empty JOB_SOURCES = every source whose keys are set.
    # Scrape-tier sources (HTML scraping) stay off until JOB_SOURCES_ALLOW_SCRAPING=true.
    job_sources: str = ""
    job_sources_allow_scraping: bool = False
    job_source_timeout_seconds: float = 120.0
    jobdata_api_key: Optional[str] = None
    aidevboard_api_key: Optional[str] = None
    fantastic_jobs_api_key: Optional[str] = None
    fantasticjobs_api_key: Optional[str] = None
    careerjet_api_key: Optional[str] = None
    careerjet_locale_code: str = "en_US"
    usajobs_api_key: Optional[str] = None
    usajobs_email: Optional[str] = None
    # Proxy pool (src/job_sources/proxy_pool.py). Datacenter proxies from Webshare; empty key = direct.
    webshare_api_key: Optional[str] = None          # dashboard -> API; never a VITE_* variable
    webshare_rotate_host: str = "p.webshare.io"     # backbone endpoint: every request exits from a new IP
    webshare_rotate_port: int = 80
    webshare_rotate_username: Optional[str] = None  # e.g. abcdwxyz-rotate
    webshare_rotate_password: Optional[str] = None
    proxy_cooldown_seconds: float = 300.0           # rest after a 429/403 before reuse
    proxy_dead_after_failures: int = 5              # consecutive network failures before quarantine
    proxy_monthly_bytes: int = 800_000_000          # budget per calendar month (Webshare free = 1 GB; keep headroom)
    proxy_max_page_bytes: int = 200_000             # stop reading a page after this many bytes
    job_sources_use_proxy: bool = True              # keyless public sources use the pool when Webshare is configured
    job_sources_proxy_host_interval: float = 0.25   # per-host gap for job-board APIs (page fetcher keeps 2 s)
    proxy_host_min_interval_seconds: float = 2.0    # politeness: min gap between hits on one host
    provider_sync_limit: int = 50
    provider_sync_max_age_days: int = 30



    
    # Database
    database_url: str = "sqlite:///./jobs.db"
    supabase_url: Optional[str] = None
    supabase_key: Optional[str] = None
    
    # Redis
    redis_url: str = "redis://localhost:6379/0"
    
    # Google
    google_credentials_path: str = "config/google-service-account.json"
    gmail_address: Optional[str] = "outreach@jobfinder.ai"
    gmail_password: Optional[str] = None
    
    # Email Discovery APIs
    hunter_api_key: Optional[str] = None
    apollo_api_key: Optional[str] = None
    signalhire_api_key: Optional[str] = None
    signalhire_callback_url: Optional[str] = None  # Your ngrok URL + /api/signalhire/callback

    # Boolean/X-ray lead sourcing (src/agents/agent_11_query_hunter.py) —
    # ToS-compliant search backends only, never raw scraping of Google/
    # LinkedIn/X results pages. Configure ONE of the three below.
    google_cse_api_key: Optional[str] = None   # Google Custom Search JSON API key
    google_cse_id: Optional[str] = None        # Programmable Search Engine ID (cx=)
    serper_api_key: Optional[str] = None       # serper.dev — alternative to Google CSE
    serpapi_api_key: Optional[str] = None      # serpapi.com — Google search API
    serp_api_key: Optional[str] = None         # serpapi.com alias
    
    # Cloudflare Browser Rendering
    cloudflare_account_id: Optional[str] = None
    cloudflare_api_token: Optional[str] = None

    # Firecrawl — used by src/scrapers/firecrawl_scraper.py to crawl
    # startup career pages directly (get key: https://www.firecrawl.dev/app/api-keys)
    firecrawl_api_key: Optional[str] = None

    # GitHub
    github_token: Optional[str] = None

    # News API
    news_api_key: Optional[str] = None

    # Resume Evaluation & Parsing (ApyHub / SharpAPI)
    apyhub_token: Optional[str] = None
    apyhub_api_key: Optional[str] = None
    sharpapi_api_key: Optional[str] = None

    # Email provider — "smtp" | "sendgrid" | "ses"
    email_provider: str = "smtp"
    sendgrid_api_key: Optional[str] = None

    # AWS SES
    aws_access_key_id: Optional[str] = None
    aws_secret_access_key: Optional[str] = None
    aws_region: str = "us-east-1"
    aws_ses_source_arn: Optional[str] = None  # verified SES identity ARN (optional)

    # Job processing
    email_delay_seconds: float = 30.0
    job_concurrency: int = 5
    min_score: int = 50
    max_contacts: int = 3
    db_chunk_size: int = 100

    # App
    env: str = "development"
    log_level: str = "INFO"
    # Production hardening (src/api/hardening.py, src/observability.py, src/production_checks.py)
    sentry_dsn: Optional[str] = None
    # PostHog stays optional so deployments without analytics configuration can still boot.
    posthog_project_token: Optional[str] = None
    posthog_host: Optional[str] = None
    enable_api_docs: Optional[bool] = None       # default: on outside production, off in production
    allowed_hosts: str = ""                      # comma-separated Host allow-list; empty = any
    max_request_bytes: int = 2_000_000           # body cap; inbound email gets max_inbound_email_bytes
    network_enabled: bool = False
    network_max_contacts: int = 50_000             # saved contacts per account (owner's decision, 22 Nov 2026)
    network_inactive_days: int = 90                # imported contacts are deleted after this long without sign-in (0 = never)
    max_inbound_email_bytes: int = 25_000_000
    legacy_password_auth_enabled: bool = False   # /api/auth/register|login|refresh in production (Supabase Auth is the login)
    legacy_routes_enabled: bool = False          # production: non-product (legacy main.py) routes for non-admins
    # Long-lived in-process engines started by the API lifespan (outreach follow-up/reply scheduler,
    # Godfather 24x7 daemon). None = auto: on, except on serverless (Vercel sets VERCEL=1) where every
    # instance is short-lived and the Celery worker VM owns scheduled work. RUN_BACKGROUND_TASKS=true|false forces it.
    run_background_tasks: Optional[bool] = None

    @property
    def is_production(self) -> bool:
        return self.env.lower() == "production"

    @property
    def signup_credits(self) -> int:
        """Starting balance for the LEGACY password sign-up (/api/auth/register, which is 404 in production): always 0 in
        production. Customer accounts (Supabase) get `welcome_credits` instead, once per verified email."""
        return 0 if self.is_production else self.default_signup_credits

    @property
    def background_tasks_enabled(self) -> bool:
        if self.run_background_tasks is not None:
            return self.run_background_tasks
        import os

        return not os.getenv("VERCEL")

    @property
    def api_docs_enabled(self) -> bool:
        return (not self.is_production) if self.enable_api_docs is None else self.enable_api_docs

    @property
    def allowed_hosts_list(self) -> List[str]:
        return [h.strip() for h in self.allowed_hosts.split(",") if h.strip()]
    auto_send_emails: bool = False  # Human-in-the-loop review gate by default
    # Shared Jobify job catalog (src/tasks.refresh_job_catalog). Celery beat runs it at
    # minute catalog_refresh_minute of each hour in catalog_refresh_hours_utc (crontab
    # syntax). Default 02:30 + 14:30 UTC = 08:00 + 20:00 IST.
    catalog_refresh_hours_utc: str = "2,14"
    catalog_refresh_minute: int = 30
    # Keep the serverless API warm: Celery beat (on the worker VM) GETs this URL every N minutes so customers rarely
    # land on a cold start (a cold instance spends seconds booting Python before the first answer). Empty = off.
    # Production: https://api.jingalala.work/readyz (also warms the DB pool and the Redis connection).
    api_keepwarm_url: str = ""
    api_keepwarm_minutes: int = 4
    # Founder enrichment (src/jobify/founders/enrich.py): Celery beat reads a few employers' own public sites per run and
    # saves the founders it finds. Employers per run; 0 = off (the default: turn it on only after dry-running the CLI
    # `python -m src.cli founders-enrich` and checking what it finds). Runs at minute 40 of each hour in the list (UTC),
    # away from the catalog refresh. Sends nothing and calls no paid API.
    founder_enrich_chunk: int = 0
    founder_enrich_hours_utc: str = "1,5,9,13,17,21"
    founder_enrich_retry_days: int = 60
    # Company logos for the Jobs page (src/jobify/jobs/logo_enrich.py). Off by default: set JOB_LOGO_CHUNK to the number of employers
    # to look at per run (try `python -m src.cli job-logos` first). Runs at minute 10 of each hour in the list (UTC), after the
    # catalog refreshes (08:00 and 20:00 IST = 02:30 and 14:30 UTC). Reads Ashby/Lever job boards only; sends nothing.
    job_logo_chunk: int = 0
    job_logo_hours_utc: str = "3,15"
    job_logo_retry_days: int = 30
    # Comma-separated job-board title searches; empty = the defaults in src/tasks.py.
    catalog_queries: str = ""
    # GET /api/admin/catalog-runs reports stale when no run succeeded within this window.
    catalog_stale_after_hours: int = 26
    # The scheduled refresh also searches the most common saved target roles (src/services/catalog_fetch.py):
    # cost scales with distinct roles, not users. Hard caps keep it bounded.
    catalog_profile_roles_max: int = 15      # distinct saved target roles added to each scheduled refresh
    catalog_max_queries: int = 40            # ceiling on queries per refresh (configured + role-driven)
    catalog_query_cooldown_hours: int = 12   # one search per query per window, shared by every user and trigger
    # Job niches beyond software engineering (src/job_sources/niches.py): each scheduled refresh also searches this many
    # niche titles, rotating, without the pay-per-use sources. 0 = off. 24 of 95 titles = each one every ~2 days.
    catalog_niche_queries_per_run: int = 24
    # Daily employer-board sweep (src/job_sources/ats_sweep.py): every role on the configured Greenhouse/Lever/Ashby
    # boards, closed ones expired. Hours (UTC, crontab syntax) at minute 0; "" turns it off. 1 = 06:30 IST.
    ats_sweep_hours_utc: str = "1"
    # Hacker News "Who is hiring?" sweep (src/job_sources/hn_hiring.py): every post of the last HN_HIRING_MONTHS threads,
    # gone ones expired. Hours (UTC) at minute 20; "" turns it off. Posts arrive all month, so twice a day.
    hn_sweep_hours_utc: str = "3,15"
    hn_hiring_months: int = 3
    # One-time fresh-jobs fetch for a new user (and again when their target roles change). Runs on the worker,
    # never in the request, only on free-tier sources, and is bounded by the cooldowns/caps here.
    ondemand_fetch_enabled: bool = True
    jobs_scan_rows: int = 5000               # newest active jobs ranked per user (light columns only; was 2,000 full rows)
    jobs_rank_cache_seconds: int = 600       # a user's ranked ids; the key also carries the catalog version
    ondemand_max_queries: int = 5            # searches one trigger may start
    ondemand_profile_cooldown_minutes: int = 60   # per user, for the role-change trigger
    ondemand_exclude_sources: str = "theirstack,jsearch,firecrawl"   # pay-per-use / quota-billed: scheduled refresh only
    resume_import_per_hour: int = 20         # POST /api/me/profile/resume per user (local parse; abuse guard)
    # Jobify chat (src/jobify/chat/providers.py). Comma-separated fallback chain, tried in
    # order until one starts replying, e.g. "ollama" (dev) or "openrouter,hf". "echo" = stub.
    chat_provider: str = "echo"
    chat_echo_delay_ms: int = 40  # per streamed word, so Stop is testable against the stub
    # Per-user send limits: protect shared free-tier quotas (OpenRouter :free is per account).
    chat_rate_per_minute: int = 6
    chat_rate_per_day: int = 150
    # Let thinking models reason before answering (always hidden from users). Off = fast but weaker at
    # maths and at refusing "add a fake claim" requests (measured with scripts/chat_eval.py on qwen3:8b).
    # Turn on for hosted GPU providers; reasoning tokens count against chat_reasoning_max_tokens.
    chat_reasoning: bool = False
    chat_reasoning_max_tokens: int = 4096
    chat_max_tokens: int = 1024
    # Referral links (src/jobify/referrals): a new account can be credited to the person whose link brought it, but only
    # within this many hours of the account being created (an existing user opening someone's link changes nothing).
    referral_claim_window_hours: int = 72
    tailor_max_tokens: int = 6000            # a whole tailored resume as JSON (chat replies are far shorter)
    tailor_temperature: float = 0.2          # structured output: stay close to the profile
    # Resume runs (tailor, refine, import, review) never let the model "think" first, whatever CHAT_REASONING says:
    # measured 2026-11-19 on the default OpenRouter model, hidden reasoning made a tailor 54 s instead of 7 s and one
    # line rewrite 53 s instead of 1 s. Code (grounding.py, ats_review.check_rewrite) decides what is kept, not the model.
    tailor_reasoning: bool = False
    tailor_chunk_timeout_s: float = 30.0     # max wait for the next chunk in a resume run (chat_timeout_s is for chat)
    # Hard wall-clock limit on one resume run once a worker picks it up: past it the run fails and is refunded, so the
    # user always sees a result or a clear failure within about two minutes (queue wait is capped by resume_max_wait_s).
    resume_run_deadline_s: float = 90.0
    chat_temperature: float = 0.4
    chat_timeout_s: float = 60.0  # max wait for the next chunk
    # Load protection for the paid resume runs (src/jobify/resume/capacity.py). RESUME_QUEUE stays "celery" until a
    # worker that consumes the "resume" queue is running (infra/gcp/ecosystem.config.js), then set it on API + worker.
    resume_queue: str = "celery"
    resume_worker_slots: int = 2             # runs the worker executes at once (its --concurrency)
    resume_queue_max: int = 40               # queued runs accepted before new ones get "busy" (and are never charged)
    resume_avg_seconds: int = 30             # per-run estimate until enough finished runs exist to measure it
    resume_max_wait_s: int = 30              # refuse when the estimated wait passes this: wait + resume_run_deadline_s <= 2 min
    resume_stuck_after_s: int = 90           # queued this long with nothing running = the worker is down
    resume_posting_cache_seconds: int = 604_800   # share posting readings between users for a week; 0 = off (posting_cache.py)
    # Circuit breaker for the chat/resume provider chain (src/jobify/chat/breaker.py).
    llm_breaker_failures: int = 3            # consecutive failures that open a provider's breaker
    llm_breaker_cooldown_s: float = 60.0     # how long an open breaker is skipped
    chat_ollama_base_url: str = "http://localhost:11434/v1"
    chat_ollama_model: str = "qwen3:8b"
    openrouter_api_key: Optional[str] = None
    # Free model with JSON/structured-output support and a 1M context (checked against openrouter.ai/api/v1/models
    # on 2026-11-10); OpenRouter tries the fallbacks in order when it is rate-limited or down.
    chat_openrouter_model: str = "nvidia/nemotron-3.5-super-vl:free"
    chat_openrouter_fallbacks: str = "google/gemma-4-31b-it:free"
    # Optional hosted providers for the chain (CHAT_PROVIDER=custom,groq,...). Free tiers are per-account, rate-limited and
    # may log prompts: resumes are personal data, so enable them knowingly (the Resume page says text goes to a third party).
    groq_api_key: Optional[str] = None
    chat_groq_model: str = "llama-3.1-8b-instant"
    chat_gemini_model: str = "gemini-2.5-flash-lite"   # uses GEMINI_API_KEY
    hf_token: Optional[str] = None
    chat_hf_model: str = ""  # Hugging Face router model id
    # Any other OpenAI-compatible API (Alibaba Qwen, Moonshot Kimi, MiniMax, NVIDIA NIM...)
    chat_custom_base_url: str = ""
    chat_custom_api_key: Optional[str] = None
    chat_custom_model: str = ""

    # RAG assistant (src/jobify/rag/). Defaults to the self-hosted Ollama gateway the chat `custom`
    # provider points at (CHAT_CUSTOM_BASE_URL / _API_KEY / _MODEL); set RAG_* only to use a different server.
    rag_base_url: str = ""                       # OpenAI-compatible, e.g. https://llm.example.com/v1
    rag_api_key: Optional[str] = None
    rag_chat_model: str = ""                     # empty = chat_custom_model
    rag_embedding_model: str = "qwen3-embedding:0.6b"
    rag_embedding_dim: int = 1024                # must match the column the migration made (vector(1024))
    rag_top_k: int = 6
    rag_min_score: float = 0.35                  # cosine similarity floor; below it we answer "I don't know" without the model
    rag_max_context_chars: int = 6000
    rag_answer_max_tokens: int = 400
    rag_timeout_s: float = 50.0                  # CPU inference is slow and the answer is not streamed; stay under Vercel's 60 s
    rag_max_concurrent: int = 2                  # answers using the model at once (src/jobify/rag/gate.py); the CPU VM serves ~1-2
    rag_gate_retry_s: int = 15                   # Retry-After for a "busy" answer
    rag_answer_cache_seconds: int = 3600         # answers to catalog-only questions (public data), 0 = off
    rag_rate_per_minute: int = 4
    rag_rate_per_day: int = 100
    rag_python_scan_limit: int = 4000            # portable (non-pgvector) search reads at most this many rows
    # Auto-apply answer matching (src/jobify/apply/forms/answers.py). A cross-encoder behind a /rerank endpoint
    # (vLLM, TEI or Jina shape: {model, query, documents} -> results[{index, relevance_score}]) is optional; without it
    # the matcher fuses embedding similarity with word overlap. Code-level guards apply either way.
    apply_rerank_url: str = ""                   # e.g. https://llm.example.com/v1/rerank ; empty = no model reranker
    apply_rerank_model: str = "Qwen/Qwen3-Reranker-0.6B"
    apply_rerank_api_key: Optional[str] = None
    apply_rerank_min: float = 0.5                # reranker relevance needed to reuse a saved answer
    apply_match_min: float = 0.82                # fused embedding + overlap score needed without a reranker
    # Reviewed form submission (src/jobify/apply/drafts.py). Off by default: the worker needs Playwright + Chromium
    # (requirements-scrapers.txt) and nothing is ever submitted without the candidate's approval of the exact revision.
    apply_browser_enabled: bool = False
    apply_approval_hours: int = 24               # an approval older than this must be given again
    apply_verify_wait_s: int = 120               # how long a Workday send waits for the account's verification email

    # Help assistant (src/jobify/help/): answers only about using Jingalala, from the product's own FAQ/guides.
    # Cosine floor; below it the question is "not about Jingalala" and no model runs. Calibrated 2026-11-19 on the real
    # qwen3-embedding:0.6b (30 on-topic, 30 off-topic questions incl. near-misses such as "cancel my Netflix subscription"):
    # 0.50 wrongly refuses 1/30 real questions and lets 9/30 off-topic ones through to the model, whose OUT_OF_SCOPE answer is
    # the second filter; 0.55 refuses 2/30 and lets 3/30 through. The old guess (0.40) let 20/30 through.
    help_min_score: float = 0.50
    help_top_k: int = 4
    help_answer_max_tokens: int = 220
    help_rate_per_minute: int = 6
    help_rate_per_day: int = 150
    help_answer_cache_seconds: int = 86400       # answers come from public product text only, so one user's is safe for all; 0 = off
    # The hosted chat model for the help answers (embeddings stay on the shared server). Picked 2026-11-19 from a benchmark of
    # four ~25B models on 30 help questions through OpenRouter: google/gemma-3-27b-it answered 19/19 real questions
    # faithfully, refused every off-topic one, median 4.1 s (the self-hosted CPU model took 20-50 s, over Vercel's 60 s limit),
    # $0.08/$0.16 per million tokens. Non-reasoning on purpose: reasoning tokens eat max_tokens and give empty replies.
    # The key falls back to OPENROUTER_API_KEY for an openrouter.ai base URL (already set for the resume studio), so no new
    # secret is needed; with no key, or an empty base URL, the shared self-hosted model is used. EXTRA_JSON merges into the
    # request body: the default makes OpenRouter itself retry on qwen3-30b-a3b if gemma is unavailable. When the call still
    # fails the answer is the vetted passage text at once (no slow second attempt).
    help_chat_base_url: str = "https://openrouter.ai/api/v1"
    help_chat_model: str = "google/gemma-3-27b-it"
    help_chat_api_key: Optional[str] = None
    help_chat_timeout_s: float = 15.0
    help_chat_extra_json: str = '{"models": ["google/gemma-3-27b-it", "qwen/qwen3-30b-a3b-instruct-2507"]}'
    # Resume review (ATS pointers, src/jobify/resume/tailoring/ats_review.py). Runs on the worker, one short model
    # call per resume line, so the CPU-hosted small model fits; the budget stops it well inside the Celery limit.
    ats_review_model: str = "auto"               # auto = CHAT_PROVIDER (hosted, fast) when configured, else the small RAG model; or small | chain
    ats_review_max_lines: int = 6                # resume lines rewritten per review (the rest get rule-based pointers)
    ats_review_budget_s: float = 45.0            # lines not rewritten by then get rule-based pointers instead
    ats_review_concurrency: int = 3              # lines rewritten at once (OpenRouter :free allows ~20 requests a minute)
    ats_review_timeout_s: float = 30.0           # one small-model call
    ats_review_max_tokens: int = 220             # one line + a short reason
    ats_review_temperature: float = 0.3


    # Sender identity (used in outreach emails, cover letters, etc.)
    sender_name: Optional[str] = None
    linkedin_url: Optional[str] = None
    tagline: Optional[str] = None

    # Tsenta Auto-Apply Agent (YC S26)
    tsenta_api_key: Optional[str] = None
    tsenta_api_url: str = "https://api.tsenta.com/v1"
    tsenta_mode: str = "review_required"  # "review_required" | "full_auto"
    tsenta_auto_submit: bool = False
    tsenta_min_fit_score: int = 75

    # Multi-Tenant SaaS & Auth (Production Commercialization)
    multi_tenant_enabled: bool = True
    jwt_secret_key: str = "job-finder-super-secret-production-key-2026-change-in-env"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60 * 24 * 7  # 7 days
    # Legacy password sign-up only (see `signup_credits`; never used in production).
    default_signup_credits: int = 50
    # Free start (2026-11-20, owner's decision): a NEW account with a VERIFIED email gets this many AI credits, once per
    # email address ever (welcome_grants keeps a one-way hash, so deleting and re-creating the account doesn't grant
    # again). It may use the app until they are spent, as long as it has never paid; then it is asked to choose a plan.
    # This is a one-time starting balance, not a free plan. Mirrors WELCOME_CREDITS in jobify/src/data/plans.js (tested).
    welcome_credits: int = 280

    # Supabase Auth (the customer login). Tokens are verified against the project's public JWKS, so the
    # only thing needed is the project URL. Nothing here is a secret except the two optional keys below.
    supabase_url: Optional[str] = None           # https://<project-ref>.supabase.co
    supabase_audience: str = "authenticated"
    supabase_jwt_secret: Optional[str] = None    # ONLY for a legacy project that still signs with HS256
    supabase_service_role_key: Optional[str] = None  # optional: lets DELETE /api/auth/account also remove the login
    allow_dev_auth_tokens: bool = False  # enables dev_token_admin when ENV=development
    # Local-only superuser seed. Never runs in production; needs both flags (no default password).
    seed_dev_admin: bool = False
    dev_admin_password: Optional[str] = None

    # Gmail (Jobify Applications sync). Read-only scope; refresh tokens are Fernet-encrypted
    # with TOKEN_ENCRYPTION_KEY. Redirect URI must be registered on the Google OAuth client.
    google_oauth_client_id: Optional[str] = None
    google_oauth_client_secret: Optional[str] = None
    google_oauth_redirect_uri: str = "http://localhost:8000/api/gmail/callback"
    token_encryption_key: Optional[str] = None
    gmail_sync_lookback_days: int = 30
    # The read-only Gmail sync needs a restricted scope (paid yearly security assessment). Off in production until
    # that is done; the send-only connection (gmail.send, services/gmail_send.py) is unaffected.
    gmail_read_sync_enabled: bool = False
    gmail_sync_max_messages: int = 50

    # Jobify job-hunt inbox: every user gets name.xxxx@INBOX_DOMAIN. Inbound mail arrives via a
    # Cloudflare Email Worker (infra/cloudflare/inbox-worker) that POSTs the raw message to
    # /api/inbound/email signed with INBOUND_WEBHOOK_SECRET. Replies go out over plain SMTP
    # (any provider's free tier: Brevo, Resend, SES...).
    inbox_domain: Optional[str] = None
    inbound_webhook_secret: Optional[str] = None
    inbound_max_bytes: int = 10 * 1024 * 1024
    inbox_smtp_host: Optional[str] = None
    inbox_smtp_port: int = 587
    inbox_smtp_username: Optional[str] = None
    inbox_smtp_password: Optional[str] = None
    inbox_smtp_starttls: bool = True
    inbox_daily_send_limit: int = 50
    gmail_send_daily_limit: int = 25   # outreach emails per user per 24 h from their own Gmail (reputation guard)

    # Stripe Billing & Subscriptions
    stripe_secret_key: Optional[str] = None
    stripe_webhook_secret: Optional[str] = None
    stripe_price_starter: str = "price_starter_mock"
    stripe_price_pro: str = "price_pro_mock"
    stripe_price_unlimited: str = "price_unlimited_mock"
    stripe_price_pack_100: str = "price_pack_100_mock"
    stripe_price_pack_300: str = "price_pack_300_mock"

    # Dodo Payments (Merchant of Record - India UPI & Global Cards)
    dodo_payments_api_key: Optional[str] = None
    dodo_payments_webhook_secret: Optional[str] = None
    dodo_payments_environment: str = "test_mode"  # "test_mode" | "live_mode"
    # Where a Dodo customer manages or cancels a subscription (they sign in with the email they paid with). Same value as
    # POLICY.customerPortalUrl in the frontend (jobify/src/data/business.js), which the legal pages quote.
    dodo_customer_portal_url: str = "https://customer.dodopayments.com"
    # Dodo product ids (dashboard -> Products) for the two paid plans (Basic, Pro). Monthly and yearly are separate Dodo
    # products. The MONTHLY product needs a paid trial on its recurring price: trial_period_days = 7 and trial_amount in
    # cents (Basic 200, Pro 300), or the "first week" price shown on the website would not be what customers are charged.
    dodo_product_basic_monthly: Optional[str] = None
    dodo_product_basic_yearly: Optional[str] = None
    dodo_product_pro_monthly: Optional[str] = None
    dodo_product_pro_yearly: Optional[str] = None
    # One month, no autopay: ONE-TIME Dodo products at the monthly price (plan_catalog.PASS_DAYS of access, never renews).
    dodo_product_basic_once: Optional[str] = None
    dodo_product_pro_once: Optional[str] = None
    billing_provider: str = "dodo"  # "dodo" | "stripe" | "mock"

    frontend_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    @field_validator("env", mode="before")
    @classmethod
    def _exact_env(cls, value):
        """The exact-case ENV variable wins when it is set.

        Settings are read case-insensitively, so `env` and `ENV` both feed this field. PM2 copies its own app options
        into each process's environment, including `env=[object Object]` (its env block as a string); whichever came
        later in the environment won, so the production worker sometimes ran as "[object Object]": development log
        format, the wrong Sentry environment, and Gmail read-sync allowed despite its flag (2026-11-17).
        On Windows os.environ is case-insensitive, which only means both names agree there.
        """
        exact = os.environ.get("ENV")
        if exact and exact.strip():
            return exact.strip()
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.env.lower() == "production":
            default_placeholder = "job-finder-super-secret-production-key-2026-change-in-env"
            if not self.jwt_secret_key or self.jwt_secret_key == default_placeholder:
                raise ValueError(
                    "FATAL: Running with ENV=production requires setting a secure, unique JWT_SECRET_KEY in environment variables."
                )
        return self

settings = Settings()

