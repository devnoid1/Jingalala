"""Background work: everything Celery runs, one module per feature. Started through src/tasks.py (the entry point).

Where the work comes from:
  * Celery beat (exactly ONE beat process in production) puts scheduled tasks on the queue: the catalog refresh twice a
    day, Gmail sync hourly, the ghosted sweep daily, and the API keep-warm ping when configured. See app.py.
  * The API puts on-demand tasks on the queue without importing this package: src/services/task_dispatch.send(name)
    sends a task BY NAME (e.g. "src.tasks.run_resume_task"), so the API never loads the worker code.
  * Developers run the manual pipeline from the command line (`python -m src.tasks pipeline`).

Rules:
  * Every task declares name="src.tasks.<name>": moving a task between modules must never rename it.
  * No scheduled task may send email or apply anywhere (CLAUDE.md section 1; tests/test_catalog_refresh.py).
  * A task that charges credits (resume runs) refunds them itself on failure; tasks never raise on expected errors.
"""
