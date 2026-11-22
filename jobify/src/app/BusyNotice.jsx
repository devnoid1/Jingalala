import React, { useCallback, useEffect, useState } from "react";
import { Clock } from "lucide-react";
import { Button } from "./ui.jsx";

/**
 * "Very busy, you weren't charged": what to show when the backend refuses a paid AI run before charging
 * (503, code BUSY, with a retry delay; see src/jobify/resume/capacity.py). Nothing was spent, so this is a calm,
 * persistent notice with a countdown and a retry button, not an error toast that disappears.
 *
 *   const { busy, note, clear } = useBusyNotice();
 *   catch (e) { if (note(e, () => start())) return; ... }      // true when e was a BUSY refusal
 *   <BusyNotice busy={busy} onClear={clear} />
 *
 * queueText(task) is the "you're number 3 in line" line for a run that is accepted and waiting.
 */

export const isBusy = (e) => e?.status === 503 && e?.code === "BUSY";

const DEFAULT_WAIT_S = 30;
const MIN_WAIT_S = 5;

export function useBusyNotice() {
  const [busy, setBusy] = useState(null);
  const note = useCallback((e, retry) => {
    if (!isBusy(e)) return false;
    setBusy({ message: e.message, until: Date.now() + Math.max(MIN_WAIT_S, e.retryAfter || DEFAULT_WAIT_S) * 1000, retry });
    return true;
  }, []);
  const clear = useCallback(() => setBusy(null), []);
  return { busy, note, clear };
}

const remaining = (busy) => (busy ? Math.max(0, Math.ceil((busy.until - Date.now()) / 1000)) : 0);
const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

export function BusyNotice({ busy, onClear, className = "" }) {
  const [left, setLeft] = useState(() => remaining(busy));
  useEffect(() => {
    if (!busy) return undefined;
    setLeft(remaining(busy));
    const id = setInterval(() => setLeft(remaining(busy)), 1000);
    return () => clearInterval(id);
  }, [busy]);
  if (!busy) return null;
  const retry = () => { const again = busy.retry; onClear?.(); again?.(); };
  return (
    <div className={`rounded-xl border border-line bg-warning-soft text-warning-deep p-4 max-w-xl ${className}`}>
      <p role="status" className="flex items-start gap-2 text-small leading-relaxed">
        <Clock className="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
        <span>{busy.message}</span>
      </p>
      <div className="mt-3 flex items-center gap-3">
        <Button size="sm" variant="outline" onClick={retry} disabled={left > 0}>Try again</Button>
        <span className="text-caption" aria-hidden="true">{left > 0 ? `Available in ${clock(left)}` : "You can try again now"}</span>
        <button type="button" onClick={onClear} className="ml-auto text-caption underline underline-offset-2 hover:no-underline">Dismiss</button>
      </div>
    </div>
  );
}

/** "You're number 3 in line · about 2 min" for a queued run (task.queue from the API), else null. */
export function queueText(task) {
  const q = task?.status === "queued" ? task.queue : null;
  if (!q?.position) return null;
  const eta = q.etaSeconds < 60 ? "under a minute" : `about ${Math.round(q.etaSeconds / 60)} min`;
  return q.position === 1 ? `You’re next in line, wait ${eta}.` : `You’re number ${q.position} in line, wait ${eta}.`;
}
