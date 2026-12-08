import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { applyService } from "../services/applyService.js";
import { PORTAL_NAME, STATUS } from "../lib/applyDraft.js";
import { Badge, Button, Notice, Skeleton } from "./ui.jsx";

const VISIBLE_JOBS = 6;

export default function SavedPreviewQueue({ drafts, onPrepared }) {
  const [shortlist, setShortlist] = useState(null);
  const [selected, setSelected] = useState([]);
  const [showAll, setShowAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const [result, setResult] = useState(null);

  const load = useCallback(async (signal) => {
    try {
      const data = await applyService.shortlist(signal);
      if (signal?.aborted) return;
      setShortlist(data);
      setLoadError(false);
    } catch {
      if (!signal?.aborted) setLoadError(true);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const freshDrafts = new Map((drafts || []).map((draft) => [draft.id, draft]));
  const items = (shortlist?.items || []).map((item) => ({
    ...item, draftStatus: freshDrafts.get(item.draftId)?.status ?? item.draftStatus,
  }));
  const selectable = items.filter((item) => !item.draftId || item.draftStatus === "failed");
  const chosen = selected.filter((id) => selectable.some((item) => item.jobId === id));
  const canPrepare = shortlist?.enabled && shortlist.consentGranted;
  const max = shortlist?.maxSelection || 0;
  const usedSlots = drafts?.filter((draft) => draft.status === "reading").length ?? 0;

  function toggle(id) {
    setSelected(chosen.includes(id) ? chosen.filter((jobId) => jobId !== id) : [...chosen, id]);
  }

  async function prepare() {
    if (busy || !chosen.length) return;
    setBusy(true);
    setResult(null);
    try {
      const response = await applyService.prepareSavedPreviews(chosen);
      const results = response.items;
      const errors = results.filter((item) => item.error);
      const readyCount = new Set(results.filter((item) => item.draftId).map((item) => item.draftId)).size;
      setResult({ available: readyCount, errors });
      setSelected(errors.map((item) => item.jobId));
      // Show what the worker received even if the following refresh briefly fails.
      setShortlist((current) => ({
        ...current,
        items: current.items.map((item) => {
          const prepared = results.find((row) => row.jobId === item.jobId && row.draftId);
          return prepared ? { ...item, ...prepared } : item;
        }),
      }));
      await Promise.all([load(), onPrepared()]);
    } catch (err) {
      setResult({ error: err?.status ? err.message : "Couldn’t confirm which previews started. Check your applications for updates." });
      await Promise.all([load(), onPrepared()]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="saved-previews-title" className="rounded-xl border border-line bg-white p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="saved-previews-title" className="text-small font-medium">Prepare saved jobs</h2>
        <Link className="text-small underline" to="/app/jobs">Browse jobs</Link>
      </div>
      {loadError && <button type="button" className="text-small underline" onClick={() => load()}>Retry loading saved jobs</button>}
      {!shortlist && !loadError && <Skeleton className="h-12" />}
      {shortlist && items.length === 0 && <p className="text-small text-muted">Save a Greenhouse, Lever or Ashby job to prepare its employer form here.</p>}
      {items.length > 0 && (
        <>
          <p className="text-small text-muted">Preview up to {max} employer forms together for free. Each application gets its own review.</p>
          {!shortlist.enabled && <p className="text-small text-muted">Employer previews are currently unavailable.</p>}
          {shortlist.enabled && !shortlist.consentGranted && (
            <p className="text-small"><Link className="underline" to="/app/apply-settings">Enable application permission in Apply settings</Link> to start previews.</p>
          )}
          <ul className="divide-y divide-line">
            {(showAll ? items : items.slice(0, VISIBLE_JOBS)).map((item) => {
              const label = [item.title, item.company].filter(Boolean).join(" at ");
              const active = item.draftId && item.draftStatus !== "failed";
              const selectedItem = chosen.includes(item.jobId);
              return (
                <li key={item.jobId} className="flex min-h-12 items-center gap-3 py-2">
                  {!active && (
                    <label className="flex min-h-11 min-w-9 cursor-pointer items-center justify-center">
                      <input type="checkbox" className="h-4 w-4 accent-brand" aria-label={`Preview ${label}`}
                        disabled={busy || !canPrepare || (!selectedItem && chosen.length >= max)}
                        checked={selectedItem} onChange={() => toggle(item.jobId)} />
                    </label>
                  )}
                  <div className="min-w-0 flex-1">
                    <p className="text-small font-medium">{label}</p>
                    <p className="text-caption text-muted">{[item.location, PORTAL_NAME[item.portal]].filter(Boolean).join(" · ")}</p>
                  </div>
                  {active && <Link className="text-small underline" to={`/app/apply/${item.draftId}`}>
                    {STATUS[item.draftStatus]?.label || "Open application"}
                  </Link>}
                  {item.draftStatus === "failed" && <Badge tone="warning">Preview failed</Badge>}
                </li>
              );
            })}
          </ul>
          <div className="flex flex-wrap items-center justify-between gap-2">
            {items.length > VISIBLE_JOBS
              ? <button type="button" className="text-small underline" onClick={() => setShowAll(!showAll)}>
                {showAll ? "Show fewer jobs" : `Show ${items.length} recent saved jobs`}
              </button>
              : <span />}
            {selectable.length > 0 && <Button disabled={!canPrepare || !chosen.length || busy || usedSlots >= max} onClick={prepare}>
              {busy ? "Starting previews…" : chosen.length ? `Prepare previews · ${chosen.length}` : "Prepare previews"}
            </Button>}
          </div>
          {usedSlots >= max && <p className="text-caption text-muted">All preview slots are in use. More become available as the forms finish.</p>}
        </>
      )}
      {result && (
        <Notice tone={result.error || result.errors?.length ? "warning" : "success"}>
          <div role="status">
            {result.error && <p>{result.error}</p>}
            {result.available > 0 && <p>{result.available} {result.available === 1 ? "application" : "applications"} in your review list.</p>}
            {result.errors?.length > 0 && (
              <ul className="list-disc pl-5">
                {result.errors.map(({ jobId, error }) => {
                  const item = items.find((job) => job.jobId === jobId);
                  return <li key={jobId}>{item?.title || "Saved job"} · {error.message}</li>;
                })}
              </ul>
            )}
          </div>
        </Notice>
      )}
    </section>
  );
}
