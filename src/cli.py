"""
cli.py — NEXUS command-line interface.

Usage:
    python -m src.cli <command> [args]

Commands:
    tracker                     Regenerate data/applications.md
    status <app_id> <Status>    Update an application's status
    scan <query>                Fetch new jobs for a search query
    firecrawl-scan               Scrape top Indian startup career pages → DB + Sheet + outreach
    process-async <query>       Process jobs using async pipeline (NEW)
    pipeline                    List pending entries in data/pipeline.md
    verify                      DB health check (orphans, nulls, integrity)
    dedup                       Remove duplicate job entries
    normalize                   Fix non-canonical status values in DB
    digest                      Print weekly outreach digest

Run `python -m src.cli help` to see this message.
"""

import argparse
import asyncio
import json
import logging
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")

# ---------------------------------------------------------------------------
# Lazy imports — only pull heavy deps when needed
# ---------------------------------------------------------------------------

def _db():
    from src.database import SessionLocal
    return SessionLocal()

TRACKER_PATH   = Path("data/applications.md")
PIPELINE_PATH  = Path("data/pipeline.md")
QUEUE_PATH     = Path("data/outreach_queue.json")

CANONICAL_STATUSES_DB = {
    "pending", "ready", "applied", "interview", "offer", "rejected", "skip", "skipped"
}

# ---------------------------------------------------------------------------
# tracker
# ---------------------------------------------------------------------------

def cmd_tracker(_args):
    """Regenerate data/applications.md from DB."""
    from src.tracker import generate
    content = generate()
    row_count = content.count("\n| ") - 2
    print(f"Tracker written → {TRACKER_PATH}  ({max(row_count, 0)} applications)")


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------

def cmd_status(args):
    """Update an application's status."""
    from src.tracker import generate, update_status
    try:
        app_id = int(args.app_id)
    except ValueError:
        print(f"ERROR: app_id must be an integer, got: {args.app_id}", file=sys.stderr)
        sys.exit(1)
    try:
        update_status(app_id, args.status)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
    generate()
    print(f"Tracker regenerated → {TRACKER_PATH}")


# ---------------------------------------------------------------------------
# scan
# ---------------------------------------------------------------------------

def cmd_scan(args):
    """Fetch new jobs from all scrapers for a query."""
    query = args.query or "software engineer"

    async def _run():
        from src.job_processor import JobProcessor, ProcessorConfig
        cfg = ProcessorConfig(auto_send_emails=False)
        processor = JobProcessor(config=cfg)
        try:
            stored = await processor.fetch_and_store_jobs(query=query)
            print(f"Fetched and stored {stored} new jobs for: '{query}'")
            print("Run `python -m src.cli tracker` to regenerate the tracker.")
        finally:
            await processor.close()

    asyncio.run(_run())


# ---------------------------------------------------------------------------
# firecrawl-scan
# ---------------------------------------------------------------------------

def cmd_firecrawl_scan(args):
    """Scrape top Indian startup career pages via Firecrawl, store + outreach."""
    import argparse as _argparse

    from firecrawl_startup_pipeline import run as _pipeline_run

    pipeline_args = _argparse.Namespace(
        query=args.query or "",
        send=args.send,
        max_companies=args.max_companies or 0,
        max_contacts=args.max_contacts or 2,
    )
    asyncio.run(_pipeline_run(pipeline_args))


# ---------------------------------------------------------------------------
# process-async (new async pipeline command)
# ---------------------------------------------------------------------------

def cmd_process_async(args):
    """
    Process jobs using the new async pipeline.
    
    This uses the fully async pipeline with:
    - O(1) memory usage via streaming
    - Concurrent processing with worker pool
    - Automatic retry with exponential backoff
    - Rate limiting for external APIs
    """
    query = args.query or "software engineer"
    resume_path = args.resume or "data/resume.txt"
    
    if not Path(resume_path).exists():
        print(f"ERROR: Resume file not found: {resume_path}", file=sys.stderr)
        print("Create a resume file or specify --resume path", file=sys.stderr)
        sys.exit(1)
    
    resume_text = Path(resume_path).read_text(encoding="utf-8")
    
    async def _run():
        try:
            from src.async_pipeline import AsyncJobPipeline, ProcessorConfig
            from src.async_pipeline.processor import AsyncJobProcessor
            
            # Configure pipeline
            config = ProcessorConfig(
                worker_count=args.workers or 5,
                queue_size=args.queue_size or 100,
                max_concurrent_api_calls=args.max_concurrent or 3,
                llm_rate_limit=args.llm_rate or 10,
                email_rate_limit=args.email_rate or 2,
                scraper_rate_limit=args.scraper_rate or 30,
                log_level=args.log_level or "INFO",
                min_score=args.min_score or 50,
            )
            
            # Create pipeline
            pipeline = AsyncJobPipeline(config=config)
            
            # Create and set processor
            processor = AsyncJobProcessor(
                config=config,
                resume_text=resume_text,
            )
            pipeline.set_processor(processor.process_job)
            
            print(f"\nStarting async pipeline for: '{query}'")
            print(f"  Workers: {config.worker_count}")
            print(f"  Queue size: {config.queue_size}")
            print(f"  Min score: {config.min_score}")
            print(f"  Resume: {resume_path}\n")
            
            # Run pipeline
            import time
            start_time = time.monotonic()
            
            results = await pipeline.run(
                query=query,
                resume_text=resume_text,
                filters={"min_score": config.min_score},
            )
            
            elapsed = time.monotonic() - start_time
            
            # Report results
            completed = sum(1 for r in results if r.status.value == "completed")
            failed = sum(1 for r in results if r.status.value == "failed")
            
            print(f"\n{'='*60}")
            print(f"Pipeline Complete")
            print(f"{'='*60}")
            print(f"  Total jobs: {len(results)}")
            print(f"  Completed: {completed}")
            print(f"  Failed: {failed}")
            print(f"  Time: {elapsed:.2f}s")
            print(f"  Throughput: {len(results)/elapsed:.2f} jobs/sec")
            print(f"{'='*60}\n")
            
            # Show metrics if available
            if pipeline.metrics_collector:
                print("Metrics:")
                pipeline.log_metrics_summary()
            
            # Cleanup
            await pipeline.close()
            
            print("\nRun `python -m src.cli tracker` to regenerate the tracker.")
            
        except ImportError as e:
            print(f"ERROR: Async pipeline not available: {e}", file=sys.stderr)
            print("Install required dependencies: pip install aiosqlite httpx", file=sys.stderr)
            sys.exit(1)
        except Exception as e:
            print(f"ERROR: Pipeline execution failed: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    asyncio.run(_run())


# ---------------------------------------------------------------------------
# pipeline
# ---------------------------------------------------------------------------

def cmd_pipeline(_args):
    """Show pending entries in data/pipeline.md."""
    if not PIPELINE_PATH.exists():
        print(f"Pipeline file not found: {PIPELINE_PATH}")
        print("Create data/pipeline.md and add job URLs to the Pending table.")
        return

    content = PIPELINE_PATH.read_text(encoding="utf-8")
    lines = content.splitlines()

    pending = []
    in_pending = False
    for line in lines:
        if line.strip().startswith("## Pending"):
            in_pending = True
            continue
        if line.strip().startswith("## ") and in_pending:
            break
        if in_pending and line.startswith("|") and "---" not in line and "Company" not in line:
            parts = [p.strip() for p in line.split("|") if p.strip()]
            if len(parts) >= 2 and parts[0].lower() != "_example_":
                pending.append(parts)

    if not pending:
        print("No pending jobs in data/pipeline.md")
        print(f"Add rows to the Pending table in {PIPELINE_PATH} then run /nexus pipeline")
        return

    print(f"\n{len(pending)} pending job(s) in pipeline:\n")
    for i, row in enumerate(pending, 1):
        company = row[0] if len(row) > 0 else "?"
        url = row[1] if len(row) > 1 else "?"
        notes = row[2] if len(row) > 2 else ""
        print(f"  {i}. {company}")
        print(f"     {url}")
        if notes:
            print(f"     Notes: {notes}")
    print()
    print("Run `/nexus pipeline` in Claude Code to evaluate all pending entries.")


# ---------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------

def cmd_verify(_args):
    """DB health check — orphaned records, null fields, status integrity."""
    from src.models import Application, Job, OutreachRecord

    db = _db()
    issues = []
    ok = []

    try:
        # 1. Total counts
        total_jobs = db.query(Job).count()
        total_apps = db.query(Application).count()
        total_outreach = db.query(OutreachRecord).count()
        print(f"\nDB Summary")
        print(f"  Jobs:     {total_jobs}")
        print(f"  Apps:     {total_apps}")
        print(f"  Outreach: {total_outreach}\n")

        # 2. Jobs with no application (unprocessed)
        from sqlalchemy.orm import aliased
        unprocessed = (
            db.query(Job)
            .outerjoin(Application, Application.job_id == Job.id)
            .filter(Application.id == None)
            .count()
        )
        if unprocessed > 0:
            issues.append(f"{unprocessed} jobs have no application record (unprocessed)")
        else:
            ok.append("All jobs have application records")

        # 3. Applications with null match_score
        null_scores = db.query(Application).filter(Application.match_score == None).count()
        if null_scores > 0:
            issues.append(f"{null_scores} applications have null match_score")
        else:
            ok.append("All applications have match scores")

        # 4. Jobs with null title or company
        bad_jobs = (
            db.query(Job)
            .filter((Job.title == None) | (Job.company == None))
            .count()
        )
        if bad_jobs > 0:
            issues.append(f"{bad_jobs} jobs have null title or company")
        else:
            ok.append("All jobs have title and company")

        # 5. Non-canonical statuses
        all_statuses = [r[0] for r in db.query(Application.status).all()]
        bad_statuses = [s for s in all_statuses if s and s.lower() not in CANONICAL_STATUSES_DB]
        if bad_statuses:
            unique_bad = set(bad_statuses)
            issues.append(f"{len(bad_statuses)} applications have non-canonical statuses: {unique_bad}")
            issues.append("  → Fix with: python -m src.cli normalize")
        else:
            ok.append("All application statuses are canonical")

        # 6. Outreach records with no job
        orphan_outreach = (
            db.query(OutreachRecord)
            .outerjoin(Job, Job.id == OutreachRecord.job_id)
            .filter(Job.id == None)
            .count()
        )
        if orphan_outreach > 0:
            issues.append(f"{orphan_outreach} outreach records reference deleted jobs")
        else:
            ok.append("All outreach records reference valid jobs")

        # 7. Duplicate job_ids
        from sqlalchemy import func
        dup_job_ids = (
            db.query(Job.job_id, func.count(Job.job_id).label("cnt"))
            .group_by(Job.job_id)
            .having(func.count(Job.job_id) > 1)
            .count()
        )
        if dup_job_ids > 0:
            issues.append(f"{dup_job_ids} duplicate job_id groups found")
            issues.append("  → Fix with: python -m src.cli dedup")
        else:
            ok.append("No duplicate job_ids")

    finally:
        db.close()

    print("Health Check Results")
    print("=" * 40)
    for msg in ok:
        print(f"  OK   {msg}")
    for msg in issues:
        print(f"  WARN {msg}")
    print()
    if issues:
        print(f"{len(issues)} issue(s) found. See WARN lines above.")
        sys.exit(1)
    else:
        print("All checks passed.")


# ---------------------------------------------------------------------------
# dedup
# ---------------------------------------------------------------------------

def cmd_dedup(_args):
    """Remove duplicate job entries (same title + company), keep newest."""
    from sqlalchemy import func
    from src.models import Application, Job, OutreachRecord

    db = _db()
    removed = 0

    try:
        # Find groups with duplicate (title, company)
        dup_groups = (
            db.query(Job.title, Job.company, func.count(Job.id).label("cnt"))
            .group_by(Job.title, Job.company)
            .having(func.count(Job.id) > 1)
            .all()
        )

        if not dup_groups:
            print("No duplicates found.")
            return

        print(f"Found {len(dup_groups)} duplicate group(s). Removing older entries...\n")

        for title, company, cnt in dup_groups:
            dupes = (
                db.query(Job)
                .filter(Job.title == title, Job.company == company)
                .order_by(Job.id.desc())
                .all()
            )
            # Keep the newest (first after desc sort), delete the rest
            to_delete = dupes[1:]
            for job in to_delete:
                # Delete related records first (FK constraint)
                db.query(Application).filter(Application.job_id == job.id).delete()
                db.query(OutreachRecord).filter(OutreachRecord.job_id == job.id).delete()
                db.delete(job)
                removed += 1
                print(f"  Removed: [{job.id}] {company} — {title}")

        db.commit()
        print(f"\nRemoved {removed} duplicate job(s).")
        print("Regenerating tracker...")

    finally:
        db.close()

    from src.tracker import generate
    generate()
    print(f"Tracker updated → {TRACKER_PATH}")


# ---------------------------------------------------------------------------
# normalize
# ---------------------------------------------------------------------------

def cmd_normalize(_args):
    """Standardize non-canonical status values in Application table."""
    from src.models import Application

    # Map known variants → canonical DB value
    STATUS_ALIASES = {
        "new":         "pending",
        "evaluating":  "pending",
        "evaluated":   "ready",
        "outreach":    "ready",
        "replied":     "applied",
        "responded":   "applied",
        "interviewing":"interview",
        "hired":       "offer",
        "declined":    "rejected",
        "discarded":   "skip",
        "no apply":    "skip",
        "skip":        "skip",
        "skipped":     "skip",
    }

    db = _db()
    fixed = 0

    try:
        apps = db.query(Application).all()
        for app in apps:
            raw = (app.status or "").lower().strip()
            if raw in CANONICAL_STATUSES_DB:
                continue
            canonical = STATUS_ALIASES.get(raw)
            if canonical:
                print(f"  App {app.id}: '{app.status}' → '{canonical}'")
                app.status = canonical
                app.updated_at = datetime.utcnow()
                fixed += 1
            else:
                print(f"  UNKNOWN status App {app.id}: '{app.status}' — setting to 'pending'")
                app.status = "pending"
                app.updated_at = datetime.utcnow()
                fixed += 1

        if fixed:
            db.commit()
            print(f"\nNormalized {fixed} status value(s).")
            print("Regenerating tracker...")
            from src.tracker import generate
            generate()
            print(f"Tracker updated → {TRACKER_PATH}")
        else:
            print("All statuses are already canonical. Nothing to do.")

    finally:
        db.close()


# ---------------------------------------------------------------------------
# digest
# ---------------------------------------------------------------------------

def cmd_drafts(args):
    """Show pending outreach drafts saved by the pipeline."""
    import json

    if not QUEUE_PATH.exists():
        print("No drafts yet. Run the pipeline first: bash scripts/nexus_cron.sh")
        return

    queue = json.loads(QUEUE_PATH.read_text())
    status_filter = getattr(args, "status", "pending")
    shown = [d for d in queue if d["status"] == status_filter]

    if not shown:
        all_statuses = set(d["status"] for d in queue)
        print(f"No '{status_filter}' drafts. Statuses in queue: {all_statuses}")
        return

    print(f"\n{'='*60}")
    print(f"Outreach Drafts — {status_filter.upper()}  ({len(shown)} of {len(queue)} total)")
    print(f"{'='*60}\n")

    for d in shown:
        score_bar = "█" * int(d["personalization_score"] / 10)
        print(f"ID: {d['id']}  |  {d['company']}  |  Score: {d['personalization_score']:.0f}/100 {score_bar}")
        print(f"To: {d['contact_name']} <{d['contact_email'] or 'email TBD'}>")
        print(f"Subject: {d['subject']}")
        print(f"Created: {d['created_at'][:16]}")
        print()
        print(d["body"])
        if d.get("subject_variants") and len(d["subject_variants"]) > 1:
            print(f"\nAlt subjects:")
            for i, s in enumerate(d["subject_variants"][1:], 2):
                print(f"  [{i}] {s}")
        print(f"\n{'─'*60}\n")

    print(f"To send a draft:  python -m src.cli send <id>")
    print(f"To skip a draft:  python -m src.cli skip <id>")
    print(f"To see sent:      python -m src.cli drafts --status sent\n")


def cmd_send(args):
    """Approve and send a specific draft by ID."""
    import json, asyncio

    if not QUEUE_PATH.exists():
        print("No draft queue found.", file=sys.stderr)
        sys.exit(1)

    queue = json.loads(QUEUE_PATH.read_text())
    draft = next((d for d in queue if d["id"] == args.draft_id), None)

    if not draft:
        print(f"Draft '{args.draft_id}' not found.", file=sys.stderr)
        print(f"Available IDs: {[d['id'] for d in queue if d['status'] == 'pending']}")
        sys.exit(1)

    if draft["status"] != "pending":
        print(f"Draft '{args.draft_id}' is already '{draft['status']}' — nothing to do.")
        return

    # Show what will be sent and ask for confirmation
    print(f"\nAbout to send:")
    print(f"  To:      {draft['contact_name']} <{draft['contact_email'] or 'NO EMAIL — will skip'}>")
    print(f"  Company: {draft['company']}")
    print(f"  Subject: {draft['subject']}")
    print(f"\n{draft['body']}\n")

    if not draft.get("contact_email"):
        print("WARNING: No email address found for this contact. Marking as skipped.")
        draft["status"] = "skipped"
        QUEUE_PATH.write_text(json.dumps(queue, indent=2))
        return

    confirm = input("Send? [y/N] ").strip().lower()
    if confirm != "y":
        print("Cancelled.")
        return

    # Send via OutreachOrchestrator — the single send path shared with the
    # cron job, the API's frontend button, and the async pipeline's own
    # non-dry-run path. Uses subject_override/body_override so the
    # human-approved draft content is sent verbatim instead of being
    # regenerated.
    #
    # Draft job_id/job_title/job_url (see PersonalizedOutreach in
    # src/personalization/models.py) let orchestrator.orchestrate()'s DB
    # dedup check (_already_sent) actually do something for this path now,
    # same as the other callers. Drafts saved before this field existed
    # simply won't have it and fall back to rate-limiting only.
    async def _send():
        try:
            from src.outreach_orchestrator import OutreachOrchestrator
            from src.contact_finder import Contact

            orchestrator = OutreachOrchestrator(dry_run=False)
            contact = Contact(
                name             = draft["contact_name"],
                email            = draft["contact_email"],
                title            = "",
                company          = draft["company"],
                confidence_score = int(draft["personalization_score"]),
            )

            try:
                results = await orchestrator.orchestrate(
                    contacts=[contact],
                    # Newer drafts carry real job linkage from
                    # PersonalizedOutreach (see src/personalization/models.py);
                    # older queue entries written before that field existed
                    # won't have it, so this degrades gracefully to no DB
                    # dedup for those (rate limiting still applies).
                    job_title=draft.get("job_title", ""),
                    job_url=draft.get("job_url", ""),
                    job_id=draft.get("job_id"),
                    subject_override=draft["subject"],
                    body_override=draft["body"],
                )
            finally:
                await orchestrator.stop_background_tasks()

            result = results[0] if results else None
            if result is None:
                print("Send error: orchestrator returned no result", file=sys.stderr)
                return False
            if result.status != "sent":
                print(f"Send not completed: {result.status} ({result.reason})", file=sys.stderr)
                return False
            return True
        except Exception as e:
            print(f"Send error: {e}", file=sys.stderr)
            return False

    success = asyncio.run(_send())

    # Update queue
    from datetime import datetime
    draft["status"]  = "sent" if success else "failed"
    draft["sent_at"] = datetime.utcnow().isoformat()
    QUEUE_PATH.write_text(json.dumps(queue, indent=2))

    if success:
        print(f"✅ Sent to {draft['contact_name']} at {draft['company']}")
    else:
        print(f"❌ Send failed — check logs. Draft marked 'failed'.")


def cmd_skip(args):
    """Mark a draft as skipped without sending."""
    import json

    if not QUEUE_PATH.exists():
        print("No draft queue found.", file=sys.stderr)
        sys.exit(1)

    queue = json.loads(QUEUE_PATH.read_text())
    draft = next((d for d in queue if d["id"] == args.draft_id), None)

    if not draft:
        print(f"Draft '{args.draft_id}' not found.", file=sys.stderr)
        sys.exit(1)

    draft["status"] = "skipped"
    QUEUE_PATH.write_text(json.dumps(queue, indent=2))
    print(f"Skipped draft {args.draft_id} ({draft['company']})")


def cmd_digest(_args):
    """Print the weekly NEXUS outreach digest."""
    try:
        from src.feedback.feedback_loop import FeedbackLoop
        loop = FeedbackLoop()
        snapshot = loop.run_weekly_analysis()
        print(snapshot.digest_markdown)
    except Exception as e:
        print(f"ERROR generating digest: {e}", file=sys.stderr)
        print("Make sure the feedback loop DB has data (run the pipeline first).")
        sys.exit(1)


# ---------------------------------------------------------------------------
# VC Intelligence (100 Global VC Firms)
# ---------------------------------------------------------------------------

def cmd_backfill_skill_keys(args):
    """Fill jobs.skill_keys (skills derived from each posting) for rows that have none yet."""
    from src.database import SessionLocal
    from src.jobify.jobs import rank_cache
    from src.jobify.jobs.facets import backfill_skill_keys, pending_count

    db = SessionLocal()
    try:
        before = pending_count(db)
        done = backfill_skill_keys(db)
        rank_cache.bump_catalog_version()
        print(f"skill_keys backfill: {done} of {before} pending jobs filled")
    finally:
        db.close()


def cmd_founders_import(args):
    """Load every founder/startup dataset in the repo into the Jobify Founders tables (idempotent)."""
    from src.database import SessionLocal
    from src.vc_intelligence.import_founder_data import run_import
    db = SessionLocal()
    try:
        stats = run_import(db)
        print("Founder data import complete:")
        for k, v in stats.items():
            print(f"  {k:22} {v}")
    finally:
        db.close()


def cmd_catalog_niches(args):
    """Search the job niches (src/job_sources/niches.py) into the Job table, free sources only. Lists them by default."""
    import asyncio as _asyncio

    from src.core.config import settings
    from src.database import SessionLocal
    from src.job_sources import fetch_and_store
    from src.job_sources.niches import NICHES, all_queries
    from src.job_sources.registry import enabled_sources

    if args.category:
        wanted = {c.lower() for c in args.category}
        queries = [t for cat, titles in NICHES.items() if cat.lower() in wanted for t in titles]
        if not queries:
            print(f"error: no niche named {args.category}. Niches: {', '.join(NICHES)}")
            sys.exit(2)
    else:
        queries = all_queries()
    queries = queries[: args.limit] if args.limit else queries
    if not args.run:
        for cat, titles in NICHES.items():
            print(f"{cat}: {', '.join(titles)}")
        host = settings.database_url.split("@")[-1].split("/")[0] or "the database"     # host only, never credentials
        print(f"\n{len(queries)} searches selected. Add --run to fetch them into {host}.")
        return
    skip = {n.strip().lower() for n in settings.ondemand_exclude_sources.split(",") if n.strip()}
    sources = [s for s in enabled_sources() if s.name not in skip]          # niche searches never spend paid quotas
    total = 0
    with SessionLocal() as db:
        for i, q in enumerate(queries, 1):
            try:
                stored, report = _asyncio.run(fetch_and_store(db, q, sources))
            except Exception as exc:  # noqa: BLE001 - one failing search must not stop the rest
                print(f"[{i}/{len(queries)}] {q}: failed ({type(exc).__name__}: {exc})")
                continue
            total += stored
            print(f"[{i}/{len(queries)}] {q}: {len(report.records)} found, {stored} new")
    print(f"done: {total} new jobs from {len(queries)} searches")


def cmd_welcome_backfill(args):
    """Give the welcome credits (once) to accounts created before they existed. A dry run unless --apply."""
    from src.core.auth import welcome
    from src.database import SessionLocal

    db = SessionLocal()
    try:
        out = welcome.backfill(db, apply=args.apply, limit=args.limit)
    finally:
        db.close()
    if out["credits"] <= 0:
        print("WELCOME_CREDITS is 0: nothing to give.")
        return
    for masked in out["accounts"]:
        print(f"  {'granted' if out['applied'] else 'would grant'} {out['credits']} credits  {masked}")
    verb = "granted to" if out["applied"] else "would be granted to"
    print(f"{out['credits']} welcome credits {verb} {out['count']} accounts"
          + ("" if out["applied"] else ". Add --apply to do it."))


def cmd_referrals(args):
    """Who shared their referral link: sign-ups and paying customers per referrer (read only)."""
    from src.database import SessionLocal
    from src.jobify.referrals import service as referrals

    db = SessionLocal()
    try:
        out = referrals.admin_report(db, detail=args.detail)
    finally:
        db.close()
    if not out["referrers"]:
        print("No referrals yet.")
        return
    print(f"{'referrer':<40} {'code':<10} {'signups':>7} {'paid':>5} {'payments':>8} {'paid USD':>9}")
    for e in out["referrers"]:
        print(f"{(e['email'] or '(no email) user ' + str(e['userId']))[:40]:<40} {e['code']:<10} {e['signups']:>7} "
              f"{e['paid']:>5} {e['payments']:>8} {e['paidUsdCents'] / 100:>9.2f}")
        for r in e.get("referred", []):
            print(f"    {(r['email'] or 'user ' + str(r['userId']))[:36]:<36} joined {(r['joinedAt'] or '')[:10]}  "
                  f"plan {r['plan'] or '-'} ({r['status'] or '-'})  payments {r['payments']}  ${r['paidUsdCents'] / 100:.2f}")
    t = out["totals"]
    print(f"{t['referrers']} referrers, {t['signups']} sign-ups, {t['paid']} paid, ${t['paidUsdCents'] / 100:.2f} paid in total")


def cmd_network_metrics(args):
    """Aggregate referral usage for a window you choose. No names or contacts; small cohorts are withheld."""
    from datetime import datetime

    from src.database import SessionLocal
    from src.jobify.network import metrics

    try:
        since, until = datetime.fromisoformat(args.since), datetime.fromisoformat(args.until)
    except ValueError:
        print("error: --since and --until must be dates like 2026-12-01")
        sys.exit(2)
    db = SessionLocal()
    try:
        try:
            out = metrics.referral_funnel(db, since=since, until=until, min_cohort=args.min_cohort)
        except ValueError as exc:
            print(f"error: {exc}")
            sys.exit(2)
        for key, value in out.items():
            print(f"{key}: {value}")
        if not out["reportable"]:
            print(f"Fewer than {args.min_cohort} different people: nothing is reported.")
    finally:
        db.close()


def cmd_founders_dedupe(args):
    """Merge portfolio companies that were imported twice (same name, e.g. Lenskart). Dry run unless --apply."""
    from src.database import SessionLocal
    from src.jobify.founders import service as founders_service
    from src.vc_intelligence import dedupe_companies

    db = SessionLocal()
    try:
        try:
            out = dedupe_companies.run(db, apply=args.apply, exclude=args.exclude)
        except ValueError as exc:       # a mistyped --exclude: nothing was written
            print(f"error: {exc}")
            sys.exit(2)
        for d in out["details"]:
            print(f"keep  {d['keep']}" + ("   [EXCLUDED: not merged]" if d["excluded"] else ""))
            for row in d["merge"]:
                print(f"  {'merged' if args.apply else 'would merge'}  {row}")
            for row in d["skip"]:
                print(f"  SKIPPED ({'excluded by you' if d['excluded'] else 'different domain, review by hand'})  {row}")
        print(f"{out['groups']} groups, {out['merged']} rows {'merged' if args.apply else 'to merge'}, "
              f"{out['skipped']} skipped; founders moved {out['founders_moved']}, dropped {out['founders_dropped']}, "
              f"unlocks moved {out['unlocks_moved']}, saves moved {out['saves_moved']}")
        if args.apply:
            founders_service.reset_catalog()
        else:
            print("Dry run: nothing changed. Re-run with --apply.")
    finally:
        db.close()


def cmd_founders_enrich(args):
    """Add founders/leaders to employers with open jobs, from each company's OWN public site, one small chunk at a time.
    Dry run unless --apply. See src/jobify/founders/enrich.py for the rules (no LinkedIn/X/search scraping, no guessed emails)."""
    import time
    from pathlib import Path

    from src.database import SessionLocal
    from src.jobify.founders import enrich, service as founders_service

    loop = getattr(args, "loop", False)
    max_chunks = getattr(args, "max_chunks", None)
    interval = getattr(args, "interval", 2.0)

    chunk_num = 0
    total_tried = 0
    total_founders = 0
    total_cos_with_people = 0

    while True:
        chunk_num += 1
        db = SessionLocal()
        try:
            out = enrich.run_chunk(db, limit=args.limit, apply=args.apply, retry_days=args.retry_days,
                                   state_path=Path(args.state), concurrency=args.concurrency, delay=args.delay)
            tried = out.get("tried", 0)
            if tried == 0:
                print("No more pending employers to enrich! All open-job employers have been processed.")
                break

            print(f"\n--- Chunk #{chunk_num} ({tried} employers) ---")
            for o in out["outcomes"]:
                people = ", ".join(f"{p.name} ({p.title}{', email' if p.email else ''}{', linkedin' if p.linkedin else ''})"
                                   for p in o.result.leaders[:enrich.MAX_PER_COMPANY])
                where = o.result.domain or "no verified site"
                print(f"  {o.target.name} [{o.target.jobs} jobs] {where}: {people or o.result.note or 'nobody found'}")

            total_tried += tried
            added = out.get("founders_added", 0)
            cos = out.get("companies_with_people", 0)
            total_founders += added
            total_cos_with_people += cos

            print(f"Chunk summary: {out['with_people']} with people, {out['no_site']} without a verified site.")
            if out["applied"]:
                print(f"Saved: {added} founders at {cos} companies. (Cumulative: {total_founders} founders at {total_cos_with_people} companies across {total_tried} employers tried).")
                founders_service.reset_catalog()
            else:
                print("Dry run: nothing saved and nothing marked as tried. Re-run with --apply to save.")

            if not loop or (max_chunks and chunk_num >= max_chunks):
                break

            print(f"Waiting {interval}s before next chunk...")
            time.sleep(interval)
        except Exception as exc:  # noqa: BLE001
            if not loop:
                raise
            print(f"Transient error in chunk #{chunk_num}: {exc}. Retrying in 5s...")
            time.sleep(5.0)
        finally:
            db.close()


def cmd_founders_agent(args):
    """The founder-finding agent: for employers with open jobs (most jobs first), find the company's website from its own
    postings, then founders / CTO / engineering leaders on that site, then Wikidata. Dry run unless --apply.
    Rules: src/jobify/founders/agent.py."""
    import json
    from pathlib import Path

    from src.database import SessionLocal
    from src.jobify.founders import agent

    db = SessionLocal()
    try:
        out = agent.run_chunk(db, limit=args.limit, apply=args.apply, retry_days=args.retry_days, state_path=Path(args.state),
                              concurrency=args.concurrency, delay=args.delay, wiki=not args.no_wikidata)
        if args.verbose:
            for f in out["found"]:
                o = f.outcome
                people = ", ".join(f"{p.name} ({p.title}{', email' if p.email else ''})" for p in o.result.leaders[:4])
                print(f"  {o.target.name} [{o.target.jobs} jobs] site={o.result.domain or '-'} ({f.domain_from}) "
                      f"via {f.people_from}: {people or o.result.note or 'nobody found'}")
        print(json.dumps({k: v for k, v in out.items() if k != "found"}, indent=1))
        if not out["applied"]:
            print("Dry run: nothing saved and nothing marked as tried. Re-run with --apply to save.")
    finally:
        db.close()


def cmd_job_logos(args):
    """Find company logos for the Jobs page from each employer's OWN Ashby/Lever job board (or a logo the Founders directory
    already has for the exact same name). Dry run unless --apply. Rules: src/jobify/jobs/logo_enrich.py (no guessed websites,
    no favicon service, no LinkedIn/X/Google)."""
    from src.database import SessionLocal
    from src.jobify.jobs import logo_enrich

    db = SessionLocal()
    try:
        out = logo_enrich.run_chunk(db, limit=args.limit, apply=args.apply, retry_days=args.retry_days,
                                    concurrency=args.concurrency, delay=args.delay)
        for e in out["examples"]:
            print(f"  {e['name']}: {e['status']}" + (f" via {e['source']} {e['logo']}" if e["logo"] else ""))
        print(f"Tried {out['tried']} employers: {out['found']} logos found ({out['from_founders']} Founders, {out['from_ashby']} Ashby, "
              f"{out['from_lever']} Lever), {out['none']} with none, {out['errors']} errors (tried again next run).")
        print("Saved." if args.apply else "Dry run: nothing saved. Re-run with --apply to save.")
    finally:
        db.close()


def cmd_ats_sweep(args):
    """Every open role on the configured Greenhouse/Lever/Ashby boards, and the roles a board no longer lists expired.
    Dry run unless --apply. Rules: src/job_sources/ats_sweep.py (only boards that answered 200 change anything)."""
    from src.database import SessionLocal
    from src.job_sources import ats_sweep

    db = SessionLocal()
    try:
        report = ats_sweep.sweep(db, args.platform or ats_sweep.PLATFORMS, apply=args.apply)
        for platform, c in report.items():
            print(f"{platform:10} boards={c['boards']} answered={c['answered']} failed={c['failed']} guarded={c['guarded']} "
                  f"listed={c['listed']} new={c['new']} expired={c['expired']} reopened={c['reopened']}")
        print("Saved." if args.apply else "Dry run: nothing saved. Re-run with --apply to save.")
    finally:
        db.close()


def cmd_hn_sweep(args):
    """Every job post of the last N Hacker News "Who is hiring?" threads; gone ones expired. Dry run unless --apply."""
    from src.database import SessionLocal
    from src.job_sources import hn_hiring

    db = SessionLocal()
    try:
        c = hn_hiring.sweep(db, args.months, apply=args.apply)
        print(" ".join(f"{k}={v}" for k, v in c.items()))
        print("Saved." if args.apply else "Dry run: nothing saved. Re-run with --apply to save.")
    finally:
        db.close()


def cmd_vc_seed_100(args):
    """Seed all 100 global VC firms into the database."""
    from src.database import SessionLocal
    from src.vc_intelligence.repository import VCIntelligenceRepository
    db = SessionLocal()
    try:
        repo = VCIntelligenceRepository(db)
        count = repo.seed_100_firms()
        print(f"Successfully seeded {count} global VC firms across 6 regions into the database.")
    finally:
        db.close()


def cmd_vc_scrape_single(args):
    """Scrape portfolio companies and discover founders for a single VC."""
    import asyncio
    from src.database import SessionLocal
    from src.vc_intelligence.repository import VCIntelligenceRepository
    from src.vc_intelligence.service import VCIntelligenceService

    db = SessionLocal()
    try:
        repo = VCIntelligenceRepository(db)
        service = VCIntelligenceService(repository=repo)
        print(f"Extracting portfolio & founders for VC: {args.slug}...")
        res = asyncio.run(service.sync_vc_firm(
            slug=args.slug,
            max_companies=args.max_companies,
            enrich_contacts=not args.no_enrich,
        ))
        print(f"Status: {res.status} | Synced: {res.companies_synced} | Updated: {res.companies_updated} | Founders: {res.founders_discovered}")
        print(res.message)
    finally:
        db.close()


def cmd_vc_scrape_batch(args):
    """Batch scrape portfolio companies and discover founders across a region."""
    import asyncio
    from src.database import SessionLocal
    from src.vc_intelligence.repository import VCIntelligenceRepository
    from src.vc_intelligence.service import VCIntelligenceService
    from src.vc_intelligence.models import BatchVCSyncRequest

    db = SessionLocal()
    try:
        repo = VCIntelligenceRepository(db)
        service = VCIntelligenceService(repository=repo)
        print(f"Starting batch VC scrape for region: {args.region}...")
        req = BatchVCSyncRequest(
            region=args.region,
            max_companies_per_firm=args.max_companies,
            enrich_contacts=not args.no_enrich,
        )
        res = asyncio.run(service.batch_sync(req))
        print(f"Batch completed: {res.total_firms_processed} firms processed, {res.total_companies_synced} companies synced, {res.total_founders_discovered} founders discovered.")
    finally:
        db.close()


def cmd_vc_scrape_continuous(args):
    """Run continuous scraping and batch harvesting of founders (50 per batch)."""
    import asyncio
    from src.vc_intelligence.continuous_runner import ContinuousVCBatchRunner

    runner = ContinuousVCBatchRunner.get_instance()
    if args.once:
        print(f"Executing single founder batch harvesting (size: {args.batch_size})...")
        res = runner.run_batch_synchronous()
        print(f"Batch #{res['batch_number']} finished: {res['founders_added']} founders added across {res['companies_added']} companies.")
        print(f"Total session harvested: {res['total_session_harvested']}.")
    else:
        print(f"Starting continuous batch harvester (batch_size={args.batch_size}, max_batches={args.max_batches}, delay={args.delay}s)...")
        print("Press Ctrl+C to stop gracefully.")
        try:
            asyncio.run(
                runner.start_continuous_loop(
                    batch_size=args.batch_size,
                    max_batches=args.max_batches,
                    delay_seconds=args.delay,
                )
            )
        except KeyboardInterrupt:
            runner.stop()
            print("\nStopped continuous harvester gracefully.")


def cmd_vc_cron(args):
    """Run local cron job harvesting batches of 50 founders periodically."""
    from src.vc_intelligence.continuous_runner import ContinuousVCBatchRunner

    runner = ContinuousVCBatchRunner.get_instance()
    if args.once:
        print(f"Executing single founder batch harvesting (size: {args.batch_size})...")
        res = runner.run_batch_synchronous(target_founders_per_batch=args.batch_size)
        print(f"Batch #{res['batch_number']} finished: {res['founders_added']} founders added across {res['companies_added']} companies.")
        print(f"Total session harvested: {res['total_session_harvested']}.")
    else:
        print(f"Starting VC Cron Daemon (batch_size={args.batch_size}, interval={args.interval}s, max_batches={args.max_batches})...")
        print("Logs streaming to logs/vc_cron.log. Press Ctrl+C to stop.")
        runner.run_cron_sync(
            interval_seconds=args.interval,
            batch_size=args.batch_size,
            max_batches=args.max_batches,
        )


# ---------------------------------------------------------------------------
# help

# ---------------------------------------------------------------------------


def cmd_crawl_nontech(args):
    """Check openings from reviewed public employer boards."""
    import json

    from src.scrapers.nontech_career_crawler import nontech_crawler

    if args.continuous:
        print(f"Starting continuous non-tech crawler daemon (Sector: {args.sector or 'All'}, Interval: {args.interval}s)...")
        asyncio.run(nontech_crawler.run_continuous(
            sector=args.sector,
            limit_companies=args.limit,
            interval_seconds=args.interval,
            apply=not args.dry_run,
            concurrency=args.concurrency,
        ))
    else:
        print(f"Starting non-tech crawl pass (Sector: {args.sector or 'All'}, Limit: {args.limit} companies)...")
        res = asyncio.run(nontech_crawler.run_crawl(sector=args.sector, limit_companies=args.limit,
                                                  apply=not args.dry_run, concurrency=args.concurrency))
        print(json.dumps(res, indent=2))


def cmd_help(_args):
    print(__doc__)


# ---------------------------------------------------------------------------
# CLI router
# ---------------------------------------------------------------------------

COMMANDS = {
    "tracker":   cmd_tracker,
    "status":    cmd_status,
    "scan":      cmd_scan,
    "crawl-nontech": cmd_crawl_nontech,
    "process-async": cmd_process_async,
    "pipeline":  cmd_pipeline,
    "verify":    cmd_verify,
    "dedup":     cmd_dedup,
    "normalize": cmd_normalize,
    "digest":    cmd_digest,
    "firecrawl-scan": cmd_firecrawl_scan,
    "vc-seed-100": cmd_vc_seed_100,
    "founders-import": cmd_founders_import,
    "founders-enrich": cmd_founders_enrich,
    "founders-agent": cmd_founders_agent,
    "founders-dedupe": cmd_founders_dedupe,
    "network-metrics": cmd_network_metrics,
    "referrals": cmd_referrals,
    "welcome-backfill": cmd_welcome_backfill,
    "catalog-niches": cmd_catalog_niches,
    "job-logos": cmd_job_logos,
    "ats-sweep": cmd_ats_sweep,
    "hn-sweep": cmd_hn_sweep,
    "backfill-skill-keys": cmd_backfill_skill_keys,
    "vc-scrape-single": cmd_vc_scrape_single,
    "vc-scrape-batch": cmd_vc_scrape_batch,
    "vc-scrape-continuous": cmd_vc_scrape_continuous,
    "vc-cron":   cmd_vc_cron,
    "drafts":    cmd_drafts,
    "send":      cmd_send,
    "skip":      cmd_skip,
    "help":      cmd_help,
}


def main():
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="NEXUS CLI — job acquisition pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="\n".join(f"  {k}" for k in COMMANDS),
    )
    parser.add_argument("--env-file", default=None, help="Path to env file to load (e.g. .env.vercel.local)")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("tracker", help="Regenerate data/applications.md")
    subparsers.add_parser("verify",  help="DB health check")
    subparsers.add_parser("dedup",   help="Remove duplicate job entries")
    subparsers.add_parser("normalize", help="Fix non-canonical status values")
    subparsers.add_parser("digest",  help="Print weekly outreach digest")
    subparsers.add_parser("pipeline", help="Show pending pipeline.md entries")
    subparsers.add_parser("help",    help="Show help")

    p_drafts = subparsers.add_parser("drafts", help="Show outreach drafts pending review")
    p_drafts.add_argument("--status", default="pending",
                          choices=["pending", "sent", "skipped", "failed"],
                          help="Filter by status (default: pending)")

    p_send = subparsers.add_parser("send", help="Send an approved draft by ID")
    p_send.add_argument("draft_id", help="Draft ID (from `drafts` command)")

    p_skip = subparsers.add_parser("skip", help="Skip a draft without sending")
    p_skip.add_argument("draft_id", help="Draft ID (from `drafts` command)")

    p_status = subparsers.add_parser("status", help="Update application status")
    p_status.add_argument("app_id", help="Application ID (from App ID column)")
    p_status.add_argument("status", help="New status")

    p_scan = subparsers.add_parser("scan", help="Fetch new jobs for a query")
    p_scan.add_argument("query", nargs="?", default="software engineer",
                        help='Search query (default: "software engineer")')

    p_firecrawl = subparsers.add_parser(
        "firecrawl-scan",
        help="Scrape top Indian startup career pages (Firecrawl) → DB + Sheet + outreach",
    )
    p_firecrawl.add_argument("--query", default="", help="Filter jobs by title keyword")
    p_firecrawl.add_argument("--send", action="store_true",
                             help="Actually send outreach emails (default: dry run)")
    p_firecrawl.add_argument("--max-companies", type=int, default=0,
                             help="Limit number of companies scanned (0 = all ~100)")
    p_firecrawl.add_argument("--max-contacts", type=int, default=2,
                             help="Max contacts to find per company (default: 2)")

    p_process_async = subparsers.add_parser("process-async", 
                                             help="Process jobs using async pipeline")
    p_process_async.add_argument("query", nargs="?", default="software engineer",
                                 help='Search query (default: "software engineer")')
    p_process_async.add_argument("--resume", default="data/resume.txt",
                                 help="Path to resume file (default: data/resume.txt)")
    p_process_async.add_argument("--workers", type=int,
                                 help="Number of concurrent workers (default: 5)")
    p_process_async.add_argument("--queue-size", type=int,
                                 help="Queue size for backpressure (default: 100)")
    p_process_async.add_argument("--max-concurrent", type=int,
                                 help="Max concurrent API calls (default: 3)")
    p_process_async.add_argument("--llm-rate", type=float,
                                 help="LLM API rate limit (default: 10)")
    p_process_async.add_argument("--email-rate", type=float,
                                 help="Email API rate limit (default: 2)")
    p_process_async.add_argument("--scraper-rate", type=float,
                                 help="Scraper rate limit (default: 30)")
    p_process_async.add_argument("--min-score", type=int,
                                 help="Minimum match score (default: 50)")
    p_process_async.add_argument("--log-level", 
                                 choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                                 help="Log level (default: INFO)")

    # VC Intelligence subparsers
    subparsers.add_parser("vc-seed-100", help="Seed 100 global VC firms into DB across 6 regions")
    subparsers.add_parser("founders-import", help="Import all repo founder/startup datasets into the Founders tables")
    p_niche = subparsers.add_parser("catalog-niches", help="Job niches beyond software (product, sales, support, security...): list, or --run to fetch them")
    p_niche.add_argument("--run", action="store_true", help="Fetch and store the jobs (default: only list the niches)")
    p_niche.add_argument("--category", action="append", metavar="NICHE", help='Only this niche, e.g. --category Sales (repeatable)')
    p_niche.add_argument("--limit", type=int, default=0, help="At most this many searches")
    p_wb = subparsers.add_parser("welcome-backfill", help="Give the welcome credits once to accounts created before they existed (dry run unless --apply)")
    p_wb.add_argument("--apply", action="store_true", help="Grant the credits (default: only list who would get them)")
    p_wb.add_argument("--limit", type=int, default=0, help="At most this many accounts (0 = all)")
    p_ref = subparsers.add_parser("referrals", help="Who shared their referral link: sign-ups and paying customers per referrer")
    p_ref.add_argument("--detail", action="store_true", help="Also list each referred account (email, plan, payments)")
    p_netm = subparsers.add_parser("network-metrics", help="Aggregate referral usage for a window (no names; small groups withheld)")
    p_netm.add_argument("--since", required=True, help="Start date, inclusive, e.g. 2026-12-01")
    p_netm.add_argument("--until", required=True, help="End date, exclusive, e.g. 2027-01-01")
    p_netm.add_argument("--min-cohort", type=int, default=10, help="Fewest different people to report a figure (default: 10)")
    p_dedupe = subparsers.add_parser("founders-dedupe", help="Merge companies imported twice, e.g. Lenskart (dry run unless --apply)")
    p_dedupe.add_argument("--apply", action="store_true", help="Merge the rows (default: only list them)")
    p_dedupe.add_argument("--exclude", action="append", default=[], metavar="NAME",
                          help="Never merge this company (repeatable), e.g. --exclude Neon. An unknown name is an error")
    p_agent = subparsers.add_parser("founders-agent", help="Founder-finding agent: website from postings, leaders from the site, then Wikidata (dry run unless --apply)")
    p_agent.add_argument("--limit", type=int, default=25, help="Employers in this chunk (default: 25)")
    p_agent.add_argument("--apply", action="store_true", help="Save people found and remember which employers were tried")
    p_agent.add_argument("--retry-days", type=int, default=60, help="Don't retry an employer for this many days (default: 60)")
    p_agent.add_argument("--state", default="data/.founder_enrich_state.json", help="Tried-employers state file")
    p_agent.add_argument("--concurrency", type=int, default=4, help="Employers looked up at once (default: 4)")
    p_agent.add_argument("--delay", type=float, default=1.0, help="Seconds a worker waits between employers (default: 1)")
    p_agent.add_argument("--no-wikidata", action="store_true", help="Skip the Wikidata step")
    p_agent.add_argument("--verbose", action="store_true", help="Print every employer and who was found")
    p_enrich = subparsers.add_parser("founders-enrich", help="Find founders for employers with open jobs from their own public sites (dry run unless --apply)")
    p_enrich.add_argument("--limit", type=int, default=25, help="Employers per chunk (default: 25)")
    p_enrich.add_argument("--apply", action="store_true", help="Save what was found and remember which employers were tried")
    p_enrich.add_argument("--retry-days", type=int, default=60, help="Don't retry an employer for this many days (default: 60)")
    p_enrich.add_argument("--state", default="data/.founder_enrich_state.json", help="Where attempts are remembered")
    p_enrich.add_argument("--concurrency", type=int, default=3, help="Companies fetched at once (default: 3)")
    p_enrich.add_argument("--delay", type=float, default=1.0, help="Seconds a worker waits between companies (default: 1)")
    p_enrich.add_argument("--loop", action="store_true", help="Run continuously chunk-after-chunk until all open-job employers are processed")
    p_enrich.add_argument("--max-chunks", type=int, default=None, help="Maximum number of chunks to run when --loop is set")
    p_enrich.add_argument("--interval", type=float, default=2.0, help="Seconds to sleep between chunks in loop mode (default: 2.0)")
    p_logos = subparsers.add_parser("job-logos", help="Find company logos for the Jobs page from employers' own Ashby/Lever boards (dry run unless --apply)")
    p_logos.add_argument("--limit", type=int, default=25, help="Employers per chunk (default: 25)")
    p_logos.add_argument("--apply", action="store_true", help="Save what was found")
    p_logos.add_argument("--retry-days", type=int, default=30, help="Don't retry an employer with no logo for this many days (default: 30)")
    p_logos.add_argument("--concurrency", type=int, default=3, help="Employers fetched at once (default: 3)")
    p_logos.add_argument("--delay", type=float, default=0.5, help="Seconds a worker waits between employers (default: 0.5)")
    p_sweep = subparsers.add_parser("ats-sweep", help="Every role on the configured Greenhouse/Lever/Ashby boards; closed ones expired (dry run unless --apply)")
    p_sweep.add_argument("--platform", nargs="+", choices=["greenhouse", "lever", "ashby"], help="Only these platforms (default: all)")
    p_sweep.add_argument("--apply", action="store_true", help="Store new roles and expire/reopen")
    p_hn = subparsers.add_parser("hn-sweep", help="Every job post of the last Hacker News 'Who is hiring?' threads (dry run unless --apply)")
    p_hn.add_argument("--months", type=int, default=3, help="Monthly threads to read (default: 3)")
    p_hn.add_argument("--apply", action="store_true", help="Store new posts and expire/reopen")
    subparsers.add_parser("backfill-skill-keys", help="Derive jobs.skill_keys from posting text for rows that have none")

    p_vc_single = subparsers.add_parser("vc-scrape-single", help="Scrape portfolio companies and founders for a specific VC")
    p_vc_single.add_argument("--slug", required=True, help="VC slug (e.g. peak-xv-partners, a16z, accel)")
    p_vc_single.add_argument("--max-companies", type=int, default=20, help="Max companies to fetch (default: 20)")
    p_vc_single.add_argument("--no-enrich", action="store_true", help="Skip founder contact discovery")

    p_vc_batch = subparsers.add_parser("vc-scrape-batch", help="Batch scrape VC firms across a region")
    p_vc_batch.add_argument("--region", default="India", choices=["US & Global", "Asia", "India", "Europe", "Latin America", "Middle East & Africa"], help="Regional group")
    p_vc_batch.add_argument("--max-companies", type=int, default=10, help="Max companies per firm (default: 10)")
    p_vc_batch.add_argument("--no-enrich", action="store_true", help="Skip founder contact discovery")

    p_vc_cont = subparsers.add_parser("vc-scrape-continuous", help="Continuous batch scraping and founder harvesting (50 per batch)")
    p_vc_cont.add_argument("--batch-size", type=int, default=50, help="Number of founders to harvest per batch (default: 50)")
    p_vc_cont.add_argument("--max-batches", type=int, default=None, help="Maximum number of batches to execute before halting")
    p_vc_cont.add_argument("--delay", type=float, default=2.0, help="Delay in seconds between successive batches (default: 2.0)")
    p_vc_cont.add_argument("--once", action="store_true", help="Harvest exactly one batch of 50 founders and exit")

    p_vc_cron = subparsers.add_parser("vc-cron", help="Run local cron job harvesting batches of 50 founders periodically")
    p_vc_cron.add_argument("--interval", type=float, default=60.0, help="Interval in seconds between periodic cron ticks (default: 60.0s)")
    p_vc_cron.add_argument("--batch-size", type=int, default=50, help="Target founders per batch (default: 50)")
    p_vc_cron.add_argument("--max-batches", type=int, default=None, help="Stop after N batches (default: None, infinite daemon)")
    p_vc_cron.add_argument("--once", action="store_true", help="Harvest exactly one batch of 50 founders and exit")

    p_crawl_nontech = subparsers.add_parser("crawl-nontech", help="Crawl non-tech enterprise career portals and ingest jobs")
    p_crawl_nontech.add_argument("--sector", default=None, help="Target sector filter (e.g. FMCG, BFSI, Manufacturing, Construction)")
    p_crawl_nontech.add_argument("--limit", type=int, default=50, help="Number of companies to crawl (default: 50)")
    p_crawl_nontech.add_argument("--concurrency", type=int, choices=range(1, 6), default=2, help="Concurrent HTTP requests (default: 2)")
    p_crawl_nontech.add_argument("--dry-run", action="store_true", help="Check public postings without writing jobs")
    p_crawl_nontech.add_argument("--continuous", action="store_true", help="Run continuously as background daemon")
    p_crawl_nontech.add_argument("--interval", type=int, default=21600, help="Interval in seconds for continuous mode (default: 21600s = 6h)")

    args = parser.parse_args()

    if getattr(args, "env_file", None):
        import dotenv
        dotenv.load_dotenv(args.env_file, override=True)
        if "src.core.config" in sys.modules:
            import src.core.config
            src.core.config.settings = src.core.config.Settings()
        if "src.database" in sys.modules or "src.core.database" in sys.modules:
            import src.core.database
            src.core.database.db_url = src.core.database.normalize_database_url(src.core.config.settings.database_url)

    if not args.command:
        cmd_help(args)
        return

    fn = COMMANDS.get(args.command)
    if not fn:
        print(f"Unknown command: {args.command}")
        cmd_help(args)
        sys.exit(1)

    fn(args)


if __name__ == "__main__":
    main()
