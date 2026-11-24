# One-click tailored resume: plan and feature status

Owner request (2026-11-24): resume tailoring calls the LLM on the Google VM and fails most of the time. Replace it
with something that works every time, and give the user a complete new resume in one click: no copying five
pointers and pasting them in by hand. Each job gets its own resume version, which the user can pick from a
dropdown and use for that job.

## Why a script and not a model

| | LLM tailoring (Phase 10/12) | Script (this plan) |
|---|---|---|
| Works every time | No: free OpenRouter quota, CPU VM at 30-55 s a line, timeouts, refunds | Yes: plain Python, no network |
| Speed | 8 s to several minutes, queued on the worker | Under 100 ms, in the request |
| Cost | Credits, plus model quota | Free to run, so free to the user |
| Invents facts | Possible: needs the grounding checks plus fallbacks | Can't by design: it only reorders, trims and re-spells the user's own words |
| Output | Five suggestions to copy and paste | A complete resume document, saved per job |

### Research summary

- The open-source tools people use (Resume-Matcher, tailor-resume, sira) all rewrite with an LLM. Only the
  ranking step (BM25/keyword overlap) is deterministic. No ready-made library tailors a resume without a model.
- Commercial "auto-tailor" products (Teal, Kickresume, Huntr, Resume Worded) make the same deterministic moves
  before any AI: put the relevant bullets first, mirror the posting's spelling of skills, lead with the job's
  keywords in Skills, retitle the summary, and drop what's irrelevant.
- We already have most of the pieces in house, with tests: `ats.py` (posting keywords and weights, requirement
  lines, line lint, relevance, a 0-100 score) and `grounding.py` (catches any claim the profile doesn't back).
- **Decision: no new dependency.** BM25 is about 30 lines of Python. YAKE and spaCy would add weight to the API
  image without improving on the skill vocabulary plus `PRACTICES` that `ats.py` already uses. KeyBERT and
  sentence-transformers need a model, which is the thing we're removing.

## What the script does (`src/jobify/resume/tailoring/auto.py`)

Input: the user's saved resume profile, plus the job's title and posting. Output: the same `units` the resume
document already renders, plus a report of every change.

1. **Read the posting.** Use `ats.analyse`: requirement lines, keywords (weights 3/2/1) and which ones the user
   already shows.
2. **Rank every bullet** with BM25 against the requirement lines and the job title, plus a boost per posting
   keyword the bullet shows.
3. **Rewrite each bullet with safe rules only:**
   - weak openings become the action they describe ("Responsible for developing X" becomes "Developed X";
     "Worked on building X" becomes "Built X"; "Helped to build X" becomes "Helped build X");
   - drop first person and buzzwords ("I", "my", "results-driven", "team player");
   - spell skills the way the posting does ("JS" becomes "JavaScript", "Postgres" becomes "PostgreSQL",
     "k8s" becomes "Kubernetes"): same skill, the posting's name;
   - when the user linked a posting skill to that role but no line names it, add "using X" to the role's most
     relevant line (the user's own claim, in the role they gave);
   - tidy up: capital first letter, no trailing period, single spaces.
   Every changed line is re-checked by `Grounding`; a line that fails goes back to the user's wording.
4. **Choose and order bullets:** the most relevant first, at most 5 per role (3 for volunteering), at most 3 per
   project, the 3 most relevant projects. Roles keep date order: recruiters read a timeline.
5. **Headline:** use the posting's job title (without seniority words) only when the user's own titles or
   headline already contain its core words. Otherwise keep the headline.
6. **Summary**, built from facts: headline, years of paid experience (calculated from dates), the posting
   keywords the user really shows, then the user's own summary sentence that best matches the posting.
7. **Skills:** the posting's keywords the user has come first, then the rest; nothing added.
8. **Report:** ATS score before and after (the same `ats.score`), the list of changes, and the posting keywords
   the resume still can't show. Those stay out of the resume: we never add a skill the user doesn't have.

## Feature status

Last updated 2026-11-24. "Done" means built, covered by tests and checked in the browser on `/demo`. Nothing here is
deployed yet: the branch is `resume/auto-tailor`.

Verified: 23 new tests plus the neighbouring suites (studio, ATS review, pipeline, grounding, architecture, customer app:
186 passed); `ruff` strict on `src/jobify`; `npm run check` (typecheck, tests, build, compliance). In the browser, one
click took the demo resume from 58 to 70, showed the four changes, rendered the document, switched to the original
resume from the dropdown, and reopened on the saved version after a reload, with no console errors.

| # | Feature | Status | Where |
|---|---|---|---|
| 1 | Deterministic tailoring engine (rank, rewrite rules, grounding guard, headline, summary, skills, report) | ✅ Done | `tailoring/auto.py`, `tests/test_resume_auto_tailor.py` |
| 2 | One-click endpoint: builds and saves the job's resume version, free and instant, no worker or model | ✅ Done | `POST /api/jobs/{id}/resume/auto`, `studio.auto_tailor` |
| 3 | Resume versions: list every tailored version, original resume included | ✅ Done | `GET /api/me/resumes` |
| 4 | Frontend: "Create my tailored resume" button applies every improvement and opens the finished resume | ✅ Done | `AtsReview.jsx`, `ResumePage.jsx`, `resumeService.js` |
| 5 | Version dropdown on the job's resume page: view or download any version (original, this job, other jobs) | ✅ Done | `ResumePage.jsx` `VersionPicker` |
| 6 | "What changed" panel: before/after score, each change, keywords still missing | ✅ Done | `ResumePage.jsx` `ChangesPanel` |
| 7 | Demo mode (`/demo` never calls the API) | ✅ Done | `resumeService.js` mock |
| 8 | Edit, undo and PDF download work on the script's resume as they did on the AI one | ✅ Done (reuses units) | `edit_unit`, `undo`, `PrintableResume` |
| 9 | AI rewrite kept as an optional extra, no longer the default path | ✅ Done | "Write it with AI" secondary button; AI line suggestions as a link under the main button |
| 9b | Live check against a real signed-in account and real postings | ⏳ After deploy | |
| 10 | Pick the resume version used on an application (stored on the card) | ⏳ Next | needs `applications.tailored_resume_id` + migration |
| 11 | Real .docx/.pdf file from the server (today the PDF comes from the browser's print dialog) | ⏳ Later | |
| 12 | Quality eval over labelled resumes and postings (like `tailoring_eval`) | ⏳ Later | |

## Rules this keeps (CLAUDE.md §1)

- Nothing invented: every word in the output comes from the profile, or is a posting's spelling of a skill the
  profile already has. Grounding re-checks each changed line, and a test runs every rule against hostile input.
- No sending, no applying: the resume is saved for the user; using it for an application is their click.
- Per-user: every query is scoped to the current user.
