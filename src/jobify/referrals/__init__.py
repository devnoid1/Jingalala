"""Referrals: every user can share a link, and the owner can see who brought which customers.

  The link     /?ref=<code> on the website. The browser keeps the code (jobify/src/lib/referral.js) through sign-in, then
               the app sends it once: POST /api/me/referral/claim. Only a new, unpaid account is credited (service.py).
  router.py    GET /api/me/referral (own link + counts), POST /api/me/referral/claim, GET /api/admin/referrals (admin)
  service.py   codes, the claim rules, and the report (sign-ups, paid accounts and USD paid, from payment_events)
  CLI          python -m src.cli referrals [--detail]

Nothing is rewarded automatically: the owner reads the report and decides. The referrer sees counts, never names.
"""
