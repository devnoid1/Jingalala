"""Interview Coach: prepare for one job's interview from the posting and the candidate's own resume, then practise.

  coach.py    the logic (no database): the prep pack (likely questions, what each checks, the candidate's own proof
              lines, STAR stories with recall prompts, honest answers for gaps, questions to ask) and the scoring of one
              practice answer (a deterministic rubric + AI strengths, fixes and a stronger version that adds no facts)
  service.py  storage, credits and the paid runs (the prep pack runs on the resume queue as kind "interview")
  router.py   /api/me/interviews, /api/jobs/{id}/interview[...]
The model drafts, code decides: proof, scores and every fact check are code. Nothing is sent anywhere on the user's behalf.
"""
