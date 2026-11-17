"""The single-candidate NEXUS pipeline (the platform before Jobify). MANUAL ONLY: nothing here is on the beat schedule.

  run_full_pipeline  ->  `python -m src.tasks pipeline`
      ├── group(scrape_query(q) for q in SCRAPE_QUERIES)   parallel (catalog.scrape_query)
      ├── score_new_jobs        keyword-score all new jobs against data/resume.txt
      ├── run_llm_pipeline      the NEXUS DAG on the top 15 (dry run: drafts only)
      └── regenerate_tracker    write data/applications.md
  send_outreach  ->  `python -m src.tasks email`: sends only if AUTO_SEND_EMAILS=true, otherwise it leaves drafts for
                     review (`python -m src.cli drafts`). Deliberately NOT part of the chain (CLAUDE.md section 1).

These read the developer's own data/resume.txt; customers never reach them.
"""

from __future__ import annotations

import json
from datetime import datetime

from celery import chain, group

from src.core.config import settings

from .app import ROOT, app, log, run_async
from .catalog import SCRAPE_QUERIES, scrape_query


def _resume_text() -> str:
    path = ROOT / "data" / "resume.txt"
    return path.read_text() if path.exists() else ""


@app.task(
    bind=True,
    name="src.tasks.score_new_jobs",
    max_retries=2,
    default_retry_delay=30,
)
def score_new_jobs(self, scrape_results=None) -> list[int]:
    """
    Keyword-score all unprocessed jobs instantly.
    Returns list of top-15 job IDs by score (sent to LLM pass next).
    `scrape_results` is the chord result from the scrape group — ignored,
    present only so this can be chained after a group().
    """
    log.info("[score] scoring unprocessed jobs…")
    try:
        from sqlalchemy.exc import IntegrityError

        from src.ai.fallback_service import FallbackAIService
        from src.core.database import SessionLocal, init_db
        from src.core.models import Application, Job

        init_db()
        resume = _resume_text()

        async def _go():
            db    = SessionLocal()
            ai    = FallbackAIService()
            unprocessed = (
                db.query(Job)
                .outerjoin(Application, Application.job_id == Job.id)
                .filter(Application.id == None)  # noqa: E711 - SQL IS NULL
                .order_by(Job.id.desc())
                .all()
            )

            if not unprocessed:
                log.info("[score] no new jobs to score")
                db.close()
                return []

            scored: list[tuple[int, float]] = []
            for job in unprocessed:
                skills = await ai.extract_skills(job.description or "")
                match  = await ai.match_resume_to_job(resume, skills)
                score  = match["match_score"]
                try:
                    app = Application(
                        job_id         = job.id,
                        match_score    = score,
                        skills_matched = json.dumps(match["matched_skills"]),
                        skills_missing = json.dumps(match["missing_skills"]),
                        status         = "ready",
                        created_at     = datetime.utcnow(),
                        updated_at     = datetime.utcnow(),
                    )
                    db.add(app)
                    db.commit()
                    scored.append((job.id, score))
                except IntegrityError:
                    db.rollback()

            db.close()
            top = sorted(scored, key=lambda x: x[1], reverse=True)[:15]
            top_ids = [jid for jid, _ in top]
            log.info("[score] scored %d jobs, top %d: %s", len(scored), len(top_ids), top_ids)
            return top_ids

        return run_async(_go())
    except Exception as exc:
        log.error("[score] failed: %s", exc, exc_info=True)
        raise self.retry(exc=exc) from exc


@app.task(
    bind=True,
    name="src.tasks.run_llm_pipeline",
    max_retries=2,
    default_retry_delay=60,
    # LLM calls can be slow — allow up to 10 min
    time_limit=600,
    soft_time_limit=540,
)
def run_llm_pipeline(self, top_ids: list[int]) -> dict:
    """
    Run the full NEXUS DAG (LLM analysis → contact intel → personalized outreach)
    on the top-scoring jobs. Dry-run mode — drafts outreach, does not send.
    """
    if not top_ids:
        log.info("[llm] no high-scoring jobs — skipping")
        return {"jds": 0, "outreaches": 0}

    log.info("[llm] running NEXUS DAG on %d jobs: %s", len(top_ids), top_ids)
    try:
        from src.core.database import SessionLocal, init_db
        from src.core.models import Job
        from src.dag.nexus_graph import build_nexus_graph
        from src.dag.state import NEXUSState

        init_db()

        async def _go():
            db   = SessionLocal()
            jobs = db.query(Job).filter(Job.id.in_(top_ids)).all()
            db.close()

            if not jobs:
                log.warning("[llm] no jobs found for IDs %s", top_ids)
                return {"jds": 0, "outreaches": 0}

            graph = build_nexus_graph()
            state = NEXUSState(
                search_queries     = [],
                resume_path        = str(ROOT / "data" / "resume.txt"),
                dry_run            = True,
                max_jobs_per_query = len(jobs),
                max_jobs_to_tailor = len(jobs),
                max_companies      = 10,
                company_size_hint  = 150,
            )
            state.scraped_jobs = jobs
            result = await graph.run(state)

            summary = {
                "jds":            len(result.jd_analyses),
                "resumes":        len(result.resume_variants),
                "avg_ats":        round(result.avg_ats_score, 1),
                "contacts":       len(result.top_contacts),
                "outreaches":     len(result.personalized_outreaches),
                "avg_outreach":   round(result.avg_personalization_score, 1),
                "runtime_s":      round(sum(result.node_timings_ms.values()) / 1000, 1),
                "errors":         result.errors[:3] if result.errors else [],
            }
            log.info("[llm] done: %s", summary)
            return summary

        return run_async(_go())
    except Exception as exc:
        log.error("[llm] failed: %s", exc, exc_info=True)
        raise self.retry(exc=exc) from exc


@app.task(
    bind=True,
    name="src.tasks.send_outreach",
    max_retries=2,
    default_retry_delay=60,
    # Sending emails with delays can take a while
    time_limit=1800,
    soft_time_limit=1740,
)
def send_outreach(self, llm_result=None) -> dict:
    """
    Run JobProcessor.process_all_jobs on all status='ready' applications.
    Finds contacts via Hunter/Apollo/GitHub and generates an AI email draft. It sends
    via SMTP only when AUTO_SEND_EMAILS=true (default false = drafts for review).
    Manual only: never add this to the beat schedule or a scheduled chain.
    llm_result is the chained input — ignored.
    """
    log.info("[outreach] starting outreach pass (auto_send=%s)…", settings.auto_send_emails)
    try:
        from src.job_processor import JobProcessor, ProcessorConfig

        cfg = ProcessorConfig(auto_send_emails=settings.auto_send_emails, min_score=50)

        async def _go():
            p = JobProcessor(config=cfg)
            resume = _resume_text()
            await p.process_all_jobs(resume_text=resume, min_score=50)
            await p.close()
            return {
                "emails_sent":   p.metrics.emails_sent,
                "emails_failed": p.metrics.emails_failed,
                "processed":     p.metrics.jobs_processed,
            }

        result = run_async(_go())
        log.info("[outreach] done: %s", result)
        return result
    except Exception as exc:
        log.error("[outreach] failed: %s", exc, exc_info=True)
        raise self.retry(exc=exc) from exc


@app.task(
    name="src.tasks.regenerate_tracker",
    max_retries=2,
    default_retry_delay=15,
)
def regenerate_tracker(llm_result=None) -> str:
    """Write data/applications.md. llm_result is the chained input — ignored."""
    log.info("[tracker] regenerating…")
    try:
        from src import tracker
        from src.core.database import SessionLocal, init_db

        init_db()
        db  = SessionLocal()
        md  = tracker.generate(db=db)
        db.close()

        out = ROOT / "data" / "applications.md"
        out.write_text(md)
        msg = f"Tracker written → {out} ({md.count(chr(10))} lines)"
        log.info("[tracker] %s", msg)
        return msg
    except Exception as exc:
        log.error("[tracker] failed: %s", exc, exc_info=True)
        raise


@app.task(name="src.tasks.run_full_pipeline")
def run_full_pipeline() -> str:
    """
    Single-candidate NEXUS pipeline. Manual only (`python -m src.tasks pipeline`); it
    is not on the beat schedule (production uses refresh_job_catalog).

    Execution graph:
      group(scrape_query × N queries)   ← all run in parallel
        → score_new_jobs                ← chord callback
        → run_llm_pipeline              ← dry run: drafts, never sends
        → regenerate_tracker

    Outreach is deliberately not in this chain: send_outreach is a separate,
    explicit command (CLAUDE.md §1).
    """
    log.info("[pipeline] NEXUS full pipeline starting — %s", datetime.utcnow().isoformat())

    workflow = chain(
        # Step 1: scrape all queries in parallel
        group(scrape_query.s(q) for q in SCRAPE_QUERIES),

        # Step 2: keyword-score all new jobs, return top-15 IDs
        score_new_jobs.s(),

        # Step 3: LLM analysis + contact intel on top matches (dry-run, no send)
        run_llm_pipeline.s(),

        # Step 4: regenerate tracker
        regenerate_tracker.s(),
    )
    result = workflow.apply_async()
    log.info("[pipeline] dispatched, root task id=%s", result.id)
    return result.id
