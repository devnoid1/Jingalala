"""Resume: reading the user's resume, the structured profile it becomes, and what's built from it.

  router.py, profile_import_router.py  upload/paste/LinkedIn import, the profile, onboarding answers, tailored resumes,
                                       the ATS check and pointers (the Jobs page upload uses profile_import_router)
  file_import.py      PDF/DOCX/TXT text extraction (size/page caps, content sniffing, no XML parser)
  studio.py           the profile store and every paid AI run (import, tailor, refine, review): charge up front,
                      queue for the worker, refund once on failure; instant local read saved before any AI
  linkedin_import.py  the user's own LinkedIn data-export ZIP (free, local, a preview until saved)
  insights.py         the evidence snapshot: numbers, scores, skill evidence, strengths, gaps (each quotes its line)
  sync.py             feeds the resume into the Jobs matching profile, only adding or filling blanks
  tailoring/          the AI pipeline: deterministic reading (resume_parse), the line-numbered model read (intake),
                      grounding (no claim the profile doesn't back), tailoring, ATS analysis and per-line pointers

Rule everywhere: the model drafts, code decides. Nothing the resume doesn't say reaches the user as a fact.
"""
