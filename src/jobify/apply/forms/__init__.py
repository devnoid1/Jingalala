"""Dry-run reading and filling of public employer application forms (auto-apply Phase 0).

Phase 0 proves that Jingalala can open a real Greenhouse, Lever or Ashby application page in a
headless browser, understand its fields, and fill them from the candidate's own data, without
ever submitting. Nothing here is wired to a route or a scheduled task: it runs from the command
line (``python -m src.jobify.apply.forms``) so the owner can measure accuracy on real postings.

* ``portals``  - which ATS a URL belongs to and where its application form lives.
* ``fields``   - the plain data a page is turned into (``FormField``) and the report types.
* ``reader``   - the in-page script that lists every field with its label, type, options.
* ``mapping``  - deterministic rules that pick a value for each field from the candidate's
  profile and approved answers. A field the rules cannot place is marked ``ask``; nothing is
  guessed, generated or invented here.
* ``dry_run``  - drives the browser. Submission is impossible by construction: every write
  request (POST/PUT/PATCH/DELETE) is aborted from the moment filling starts, submit buttons are
  disabled, and the form's submit event is cancelled. The report counts any blocked request.

Playwright is imported lazily inside ``dry_run`` so the API never loads it.
"""
