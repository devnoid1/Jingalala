"""Jobify product API: the backend for the ``jobify/`` React frontend (CLAUDE.md sections 6-9).

One package per feature. Each has a thin ``router.py`` (auth, request parsing, response shape via
``src.api.contract``) and its logic in ``service.py`` or named modules; every per-user query goes through
``scoped()``, so one user can never read another's rows.

  jobs/          the job list, a job's details, saved/applied flags, and the matching profile behind Match %
  applications/  the Applications board: cards, stages, notes, interview events, offers, the ghosted sweep
  founders/      the founders directory: search/filters, saves, and credit unlocks of founder contact details
  mail/          the Jobify inbox address, Gmail read-sync, send-from-my-Gmail, and the shared mail ingest
  resume/        resume upload and reading, the structured resume profile, insights, tailoring and ATS pointers
  onboarding/    the two-question welcome flow
  portfolio/     the public portfolio page: draft, publish, regenerate
  chat/          conversations with an LLM (backend kept; the screen is replaced by resume/)
  rag/           the cited Q&A assistant over the catalog and the user's own data

How a request flows:
  browser (jobify/src/services/*.js, Bearer Supabase token)
    -> src/api/customer_app.py (production) or main.py
    -> src/core/auth/dependencies.py: who is calling, may they call this route (public paths, route policy)
    -> <feature>/router.py -> <feature>/service.py -> src/core/models via src/core/database.get_db
  Slow work (resume runs, job fetches) is queued for the worker by name (src/services/task_dispatch.py) and
  runs in src/workers/.

Rules: this package imports only itself and the shared foundation (tests/test_architecture.py), never legacy
code; nothing here sends email or applies anywhere without an explicit user action (CLAUDE.md section 1).
"""
