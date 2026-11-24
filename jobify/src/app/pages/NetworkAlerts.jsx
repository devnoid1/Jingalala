import React, { useEffect, useRef, useState } from "react";
import { BellRing } from "lucide-react";
import { Link } from "react-router-dom";
import { networkService } from "../../services/networkService.js";
import { knownLabel } from "../../lib/networkKnown.js";
import { useApp } from "../AppProvider.jsx";
import { Badge, Notice } from "../ui.jsx";

/**
 * In-app job alerts (NET-18): recent jobs at employers where you have saved contacts. Off until switched on, shown only
 * here, never emailed or pushed. Opening the list marks what was new as seen.
 */
export default function NetworkAlerts({ revision }) {
  const { base } = useApp() || {};
  const [state, setState] = useState({ status: "loading" });
  const [busy, setBusy] = useState(false);
  const marked = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    networkService.getAlerts(controller.signal)
      .then((data) => { if (!controller.signal.aborted) setState({ status: "ready", data }); })
      .catch(() => { if (!controller.signal.aborted) setState({ status: "error" }); });
    return () => controller.abort();
  }, [revision]);

  // Once the list has been shown, what was new counts as seen next time (the markers stay for this visit).
  useEffect(() => {
    if (state.status === "ready" && state.data.enabled && state.data.newCount > 0 && !marked.current) {
      marked.current = true;
      networkService.markAlertsSeen().catch(() => {});
    }
  }, [state]);

  async function toggle(enabled) {
    setBusy(true);
    try {
      const data = await networkService.setAlerts(enabled);
      setState({ status: "ready", data });
    } catch {
      setState((current) => ({ ...current, saveError: true }));
    } finally {
      setBusy(false);
    }
  }

  const data = state.data;
  return (
    <section aria-labelledby="network-alerts-title" className="rounded-xl border border-line bg-white p-4 md:p-5">
      <h2 id="network-alerts-title" className="flex items-center gap-2 font-display text-[20px]">
        <BellRing aria-hidden="true" className="size-5 text-brand" />New jobs where you know people
        {data?.newCount > 0 && <Badge tone="success">{data.newCount} new</Badge>}
      </h2>
      {state.status === "loading" && <p className="mt-2 text-small text-muted">Loading…</p>}
      {state.status === "error" && <Notice className="mt-2" tone="warning">Couldn’t load this. Try again later.</Notice>}
      {state.status === "ready" && (
        <>
          <label className="mt-3 flex min-h-11 items-start gap-2 text-small">
            <input type="checkbox" className="mt-1 accent-brand" checked={data.enabled} aria-disabled={busy || undefined}
              onChange={(event) => !busy && toggle(event.target.checked)} />
            <span>Show jobs from the last {data.windowDays} days at employers where you have saved contacts. They appear here
              only: nothing is emailed or sent to you.</span>
          </label>
          {state.saveError && <Notice className="mt-2" tone="danger">That setting didn’t save. Try again.</Notice>}
          {data.enabled && !data.items.length && (
            <p className="mt-2 text-small text-muted">No recent jobs at employers where you know someone. New ones will show here.</p>
          )}
          {data.enabled && data.items.length > 0 && (
            <ul className="mt-3 divide-y divide-line">
              {data.items.map((item) => (
                <li key={item.jobId} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <div className="min-w-0">
                    <Link to={`${base || "/app"}/jobs?job=${item.jobId}`} className="break-words text-small font-medium hover:underline">{item.title}</Link>
                    <p className="break-words text-caption text-muted">
                      {[item.company, item.location, knownLabel(item.known), item.postedDaysAgo === 0 ? "today" : `${item.postedDaysAgo}d ago`].filter(Boolean).join(" · ")}
                    </p>
                  </div>
                  {item.isNew && <Badge tone="success">New</Badge>}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}
