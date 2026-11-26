import React, { useCallback, useEffect, useState } from "react";
import { Activity, RefreshCw, ShieldAlert } from "lucide-react";
import { adminOpsService } from "../../services/adminOpsService.js";
import { ApiError } from "../../lib/apiClient.js";
import { useApp } from "../AppProvider.jsx";
import { Badge, Button, ConfirmDialog, Notice, PageHeader, Skeleton } from "../ui.jsx";

const formatTime = (value) => value
  ? new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })
  : "—";

const statusTone = { ok: "success", partial: "warning", failed: "danger", running: "info" };
const statusLabel = { ok: "Complete", partial: "Partial", failed: "Failed", running: "Running" };

function BackfillRuns({ runs }) {
  if (!runs.length) {
    return <p className="py-8 text-center text-small text-muted">No catalog runs have been recorded yet.</p>;
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-left text-small">
        <thead className="border-b border-line text-caption text-muted">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">Started</th>
            <th scope="col" className="px-3 py-2 font-medium">Status</th>
            <th scope="col" className="px-3 py-2 font-medium text-right">Searches</th>
            <th scope="col" className="px-3 py-2 font-medium text-right">New jobs</th>
            <th scope="col" className="px-3 py-2 font-medium">Issues</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line-soft">
          {runs.map((run) => (
            <tr key={run.id}>
              <td className="px-3 py-3 whitespace-nowrap tnum">{formatTime(run.startedAt)}</td>
              <td className="px-3 py-3">
                <Badge tone={statusTone[run.status] || "neutral"}>
                  {statusLabel[run.status] || run.status}
                  {run.stuck ? " · Stuck" : ""}
                </Badge>
              </td>
              <td className="px-3 py-3 text-right tnum">{run.queries}</td>
              <td className="px-3 py-3 text-right tnum">{run.newJobs}</td>
              <td className="px-3 py-3">
                {run.failures?.length
                  ? <details>
                      <summary className="cursor-pointer underline underline-offset-2">{run.failures.length} failed</summary>
                      <ul className="mt-2 max-w-md space-y-1 text-caption text-muted">
                        {run.failures.map((failure, index) => (
                          <li key={`${failure.query}-${index}`}><span className="font-medium text-ink">{failure.query}:</span> {failure.error}</li>
                        ))}
                      </ul>
                    </details>
                  : <span className="text-muted">—</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function AdminCatalogPage() {
  const { isAdmin, subscriptionLoading, toast } = useApp();
  const [snapshot, setSnapshot] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [statusError, setStatusError] = useState("");
  const [actionError, setActionError] = useState("");
  const [accessDenied, setAccessDenied] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [queueing, setQueueing] = useState(false);
  const [queued, setQueued] = useState(null);

  const refreshRuns = useCallback(async (quiet = false) => {
    if (quiet) setRefreshing(true);
    else setLoading(true);
    setStatusError("");
    try {
      setSnapshot(await adminOpsService.getCatalogRuns());
      setAccessDenied(false);
    } catch (error) {
      if (error instanceof ApiError && [403, 404].includes(error.status)) {
        setAccessDenied(true);
        setStatusError("");
      } else {
        setStatusError(error?.message || "Couldn’t load catalog activity.");
      }
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    if (isAdmin) void refreshRuns();
  }, [isAdmin, refreshRuns]);

  const runs = snapshot?.runs || [];
  const activeRun = runs.find((run) => run.status === "running");
  const isAwaitingStart = queued && !runs.some((run) =>
    run.queries === queued.queries && Date.parse(run.startedAt) >= queued.at - 5000
  ) && Date.now() - queued.at < 5 * 60 * 1000;
  const shouldPoll = runs.some((run) => run.status === "running" && !run.stuck) || isAwaitingStart;

  useEffect(() => {
    if (!isAdmin || !shouldPoll) return undefined;
    const timer = setTimeout(() => { void refreshRuns(true); }, 15000);
    return () => clearTimeout(timer);
  }, [isAdmin, shouldPoll, snapshot, refreshRuns]);

  const queueBackfill = async () => {
    setQueueing(true);
    setActionError("");
    setConfirmOpen(false);
    try {
      const result = await adminOpsService.queueNicheBackfill();
      if (result?.queued !== true || !Number.isInteger(result.queries)) {
        throw new Error("The worker did not confirm the backfill request.");
      }
      setQueued({ at: Date.now(), queries: result.queries });
      toast(`Queued ${result.queries} niche searches.`, "success");
      await refreshRuns(true);
    } catch (error) {
      setActionError(error?.message || "Couldn’t queue the niche backfill.");
    } finally {
      setQueueing(false);
    }
  };

  if (subscriptionLoading || (isAdmin && loading)) {
    return (
      <div className="min-h-full">
        <PageHeader icon={RefreshCw} title="Job catalog" />
        <div className="max-w-[960px] mx-auto p-4 md:p-6 space-y-4">
          <Skeleton className="h-36" />
          <Skeleton className="h-56" />
        </div>
      </div>
    );
  }

  if (!isAdmin || accessDenied) {
    return (
      <div className="min-h-full">
        <PageHeader icon={ShieldAlert} title="Admin access required" />
        <div className="max-w-[640px] mx-auto p-4 md:p-6">
          <Notice tone="warning" className="rounded-lg text-left">
            This page is available only to Jingalala administrators. Sign in with an administrator account to manage the shared job catalog.
          </Notice>
        </div>
      </div>
    );
  }

  const hasActiveCatalogRun = Boolean(activeRun || isAwaitingStart || queueing);
  const catalogBusy = hasActiveCatalogRun || Boolean(statusError);
  const runNotice = queueing
    ? "Submitting the backfill…"
    : activeRun?.stuck
      ? "A catalog run is marked stuck. Check worker health before starting another."
      : activeRun
        ? "A catalog run is already active. Wait for it to finish before starting another."
        : "The backfill is queued and waiting for the worker.";

  return (
    <div className="min-h-full">
      <PageHeader icon={Activity} title="Job catalog">
        <Button variant="outline" onClick={() => void refreshRuns(true)} disabled={refreshing} aria-label="Refresh catalog activity">
          <RefreshCw className={`w-4 h-4 ${refreshing ? "motion-safe:animate-spin" : ""}`} aria-hidden="true" />
          Refresh
        </Button>
      </PageHeader>

      <div className="max-w-[960px] mx-auto p-4 md:p-6 space-y-5">
        <section aria-labelledby="niche-backfill-title" className="rounded-xl border border-line bg-white p-4 md:p-5">
          <h2 id="niche-backfill-title" className="text-ui font-semibold">One-time niche backfill</h2>
          <p className="mt-1.5 max-w-[72ch] text-small text-muted leading-relaxed">
            Queue one search for every current non-tech and specialist job niche. New matches go into the shared job catalog.
            Pay-per-use sources are skipped; the scheduled twice-daily refresh is unchanged.
          </p>
          {hasActiveCatalogRun && (
            <Notice tone="info" className="mt-4 rounded-lg text-left">
              {runNotice}
            </Notice>
          )}
          {queued && !isAwaitingStart && !runs.some((run) =>
            run.queries === queued.queries && Date.parse(run.startedAt) >= queued.at - 5000
          ) && (
            <Notice tone="warning" className="mt-4 rounded-lg text-left">
              The request was accepted, but no run has appeared yet. Check that the worker is running, then refresh.
            </Notice>
          )}
          {actionError && <Notice tone="danger" className="mt-4 rounded-lg text-left">{actionError}</Notice>}
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button onClick={() => setConfirmOpen(true)} disabled={catalogBusy}>
              <RefreshCw className="w-4 h-4" aria-hidden="true" />
              Queue niche backfill
            </Button>
            <span className="text-caption text-muted">Requires an active worker and writes only newly found jobs.</span>
          </div>
        </section>

        <section aria-labelledby="catalog-runs-title" className="rounded-xl border border-line bg-white p-4 md:p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h2 id="catalog-runs-title" className="text-ui font-semibold">Recent catalog runs</h2>
              <p className="mt-1 text-caption text-muted">
                {snapshot?.lastSuccessAt
                  ? `Last successful run: ${formatTime(snapshot.lastSuccessAt)}`
                  : "No successful run recorded yet"}
              </p>
            </div>
            {snapshot?.stale && <Badge tone="warning">Refresh overdue</Badge>}
          </div>
          {snapshot?.stale && (
            <Notice tone="warning" className="mt-4 rounded-lg text-left">
              No successful catalog run has finished within the configured {snapshot.staleAfterHours}-hour window.
            </Notice>
          )}
          {statusError && <Notice tone="danger" className="mt-4 rounded-lg text-left">{statusError}</Notice>}
          {loading
            ? <Skeleton className="mt-4 h-48" />
            : <div className="mt-4"><BackfillRuns runs={runs} /></div>}
        </section>
      </div>

      <ConfirmDialog
        open={confirmOpen}
        title="Queue every niche search?"
        message="This queues one search for every current niche title using configured non-pay-per-use sources. It may take a while and will add newly found listings to the shared catalog. It does not change the twice-daily schedule or send messages."
        confirmLabel={queueing ? "Queueing…" : "Queue backfill"}
        onConfirm={() => void queueBackfill()}
        onClose={() => !queueing && setConfirmOpen(false)}
      />
    </div>
  );
}
