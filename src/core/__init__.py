"""The shared foundation: what every part of the backend (customer API, worker, legacy platform) builds on.

  config             settings from the environment (src/core/config.py: `settings`)
  database           the SQLAlchemy engine, SessionLocal and get_db (the request-scoped session)
  models/            every table, one module per feature; `Base.metadata` is what Alembic and account deletion walk
  model_registry     imports every module that defines tables, so Alembic and create_all see the same set
  auth/              who is calling: Supabase token verification, the route policy, account deletion
  observability      JSON logs with a trace id on every line, and Sentry
  production_checks  the API refuses to start in production when a required or unsafe setting is wrong

How a request reaches the database:
  HTTP -> src/api/customer_app.py -> auth/dependencies.py (who is it? may they call this route?)
       -> a feature router (src/jobify/<feature>/router.py) -> that features service module -> models/ via database.get_db

Rules:
  * core imports nothing from features (src/jobify, src/workers, legacy packages): it is the bottom layer.
  * The old paths (src.config, src.database, src.models, src.auth.*, ...) are aliases of these modules, kept so the
    ~300 files that import them keep working. New code imports from src.core.
"""
