"""Founders: the directory of startups and their founders, with credit unlocks of contact details.

  router.py   GET /founders (search, country, industry, hiring), GET /founders/facets, saves, POST /founders/{id}/unlock
  service.py  the public catalog view (built once per process and cached, NEVER with emails), per-page unlock
              re-reads, derived country/industry/hiring, and the one-transaction unlock (charge once, idempotent)

Founder emails leave the server only for companies the caller has unlocked, and imported emails are pattern guesses
unless marked verified (the UI labels them "Unverified").
"""
