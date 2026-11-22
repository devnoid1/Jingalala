"""Onboarding: the two-question welcome flow (target roles; where to work + the required terms consent).

  service.py  validated answers saved per step (all optional except consent), the server-stamped termsAcceptedAt,
              and finish(), which pre-fills the matching profile so Jobs ranks on the first visit

Routes live in resume/router.py (GET/PUT /me/onboarding). Don't add a question unless something visible uses it.
"""
