import { useEffect, useRef, useState } from "react";
import { networkService } from "../services/networkService.js";
import { pendingBatches } from "../lib/networkKnown.js";

/**
 * Counts of saved contacts per job, fetched for the ids on screen and remembered for the session. Off (and silent) unless
 * `enabled`: the Network flag is on, the page is live, and it isn't the demo. A failed request just shows no badge.
 */
export function useKnownCounts(ids, enabled, lookup = networkService.knownAtJobs) {
  const known = useRef(new Map());          // job id -> count (0 = asked, nobody)
  const asking = useRef(new Set());
  const [, setVersion] = useState(0);
  const key = enabled ? ids.join(",") : "";

  useEffect(() => {
    if (!enabled || !key) return undefined;
    let active = true;
    const batches = pendingBatches(ids, new Map([...known.current, ...[...asking.current].map((id) => [id, -1])]));
    for (const batch of batches) {
      batch.forEach((id) => asking.current.add(id));
      lookup(batch.map(Number)).then(({ counts }) => {
        batch.forEach((id) => known.current.set(id, Number(counts?.[id]) || 0));
        if (active) setVersion((v) => v + 1);
      }).catch(() => {}).finally(() => batch.forEach((id) => asking.current.delete(id)));
    }
    return () => { active = false; };
  }, [key, enabled]); // eslint-disable-line react-hooks/exhaustive-deps

  return (id) => (enabled ? known.current.get(String(id)) || 0 : 0);
}
