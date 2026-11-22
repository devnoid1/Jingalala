"""Jobs: the shared job catalog as each user sees it, ranked by how well it fits them.

  router.py      GET /jobs (filters, sort, infinite scroll), GET /jobs/{id} (details + matchDetail), saved/applied
                 flags, GET /me, /me/subscription, and GET/PUT /me/profile (the matching profile)
  service.py     list/filter/rank and the one deterministic match_score (skills, target roles, years, location)
  facets.py      skills derived from a posting at ingest (jobs.skill_keys), so ranking never reads descriptions
  sections.py    overview/requirements/benefits read only from the posting's own headings (nothing generated)
  rank_cache.py  ranked ids cached per user/profile/filters/catalog version; bumped after each catalog refresh

Flow: the catalog is filled by src/workers/catalog.py (twice daily); a request scans the newest JOBS_SCAN_ROWS from
light columns only, scores them against the user's CandidateProfile, and returns one page. "Mark applied" only
records it (and creates a board card); nothing is ever submitted to an employer.
"""
