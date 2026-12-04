"""Dry-run application forms from the command line. Never submits.

    python -m src.jobify.apply.forms <url-or-file-of-urls> --profile candidate.json [--out DIR]

``candidate.json`` holds the fields of ``mapping.Candidate`` (``name`` may replace first/last;
``answers`` maps a question to its approved answer). One JSON report and one screenshot per
posting go to ``--out``, plus ``summary.json``; the table printed at the end is the Phase 0 gate:
required fields filled correctly, questions left for the candidate, and blocked requests.
Set ``JG_CHROMIUM`` to a Chromium binary when Playwright's own download is not installed.
"""

import argparse
import json
import os
import sys
from pathlib import Path

from .answers import default_matcher
from .dry_run import run
from .mapping import Candidate


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m src.jobify.apply.forms", description=__doc__.split("\n")[0])
    ap.add_argument("target", help="a posting URL, or a text file with one URL per line")
    ap.add_argument("--profile", required=True, help="candidate JSON (see mapping.Candidate)")
    ap.add_argument("--out", default="apply-dry-run", help="folder for reports and screenshots")
    args = ap.parse_args(argv)

    candidate = Candidate.from_dict(json.loads(Path(args.profile).read_text(encoding="utf-8")))
    path = Path(args.target)
    urls = ([u.strip() for u in path.read_text(encoding="utf-8").splitlines() if u.strip() and not u.startswith("#")]
            if path.is_file() else [args.target])
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    matcher = default_matcher(candidate.answers)   # embeddings / reranker when configured, else word overlap

    from playwright.sync_api import sync_playwright
    rows = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("JG_CHROMIUM") or None)
        for i, url in enumerate(urls, 1):
            rep = run(url, candidate, screenshot=str(out / f"{i:03d}.png"), browser=browser, matcher=matcher)
            (out / f"{i:03d}.json").write_text(json.dumps(rep.to_dict(), indent=2, default=str), encoding="utf-8")
            s = rep.summary
            rows.append({"n": i, "url": url, "portal": rep.portal, "ok": rep.ok, "error": rep.error, **s})
            print(f"{i:3d} {rep.portal or '?':10} req {s['required_filled']}/{s['required']} "
                  f"guessed {s['guessed']} ask {s['ask']} failed {s['failed']} blocked {s['blocked_requests']} "
                  f"{rep.error or ''} {url}", flush=True)
        browser.close()

    req = sum(r["required"] for r in rows)
    done = sum(r["required_filled"] for r in rows)
    total = {"postings": len(rows), "opened": sum(r["ok"] for r in rows), "required": req,
             "required_filled": done, "required_filled_pct": round(100 * done / req, 1) if req else 0.0,
             "ask": sum(r["ask"] for r in rows), "guessed": sum(r["guessed"] for r in rows), "failed": sum(r["failed"] for r in rows),
             "blocked_requests": sum(r["blocked_requests"] for r in rows)}
    (out / "summary.json").write_text(json.dumps({"total": total, "rows": rows}, indent=2), encoding="utf-8")
    print(json.dumps(total, indent=2))
    return 0 if total["opened"] else 1


if __name__ == "__main__":
    sys.exit(main())
