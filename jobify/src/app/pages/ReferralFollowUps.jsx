import React, { useEffect, useState } from "react";
import { BellDot } from "lucide-react";
import { networkService } from "../../services/networkService.js";
import { followUpLine } from "../../lib/referralTimeline.js";
import { Button } from "../ui.jsx";

/**
 * Referral requests that have waited a week or more with no recorded reply, gathered here so one isn't missed just
 * because its application was never opened. In-app only: nothing is sent. "Open" shows that application, where the
 * reminder's own actions (they replied, I was referred, dismiss) are. Renders nothing when there is nothing waiting or the
 * request fails.
 */
export default function ReferralFollowUps({ onOpen, revision = 0 }) {
  const [data, setData] = useState(null);

  useEffect(() => {
    const controller = new AbortController();
    networkService.getFollowUps(controller.signal)
      .then((result) => { if (!controller.signal.aborted) setData(result); })
      .catch(() => { if (!controller.signal.aborted) setData(null); });
    return () => controller.abort();
  }, [revision]);

  if (!data?.items?.length) return null;
  return (
    <section aria-labelledby="referral-followups-title" className="mx-4 mt-3 rounded-xl border border-line bg-warning-soft p-3 md:mx-6">
      <h2 id="referral-followups-title" className="flex items-center gap-2 text-small font-semibold text-warning-deep">
        <BellDot aria-hidden="true" className="size-4" />
        {data.total === 1 ? "1 referral request is waiting for a reply" : `${data.total} referral requests are waiting for a reply`}
      </h2>
      <ul className="mt-2 divide-y divide-line">
        {data.items.slice(0, 5).map((item) => (
          <li key={item.applicationId} className="flex flex-wrap items-center justify-between gap-2 py-1.5">
            <span className="min-w-0 break-words text-small text-ink-2">{followUpLine(item)}</span>
            <Button size="sm" variant="outline" aria-label={`Open ${item.position || "application"} at ${item.company || "this employer"}`}
              onClick={() => onOpen(String(item.applicationId))}>Open</Button>
          </li>
        ))}
      </ul>
      {data.total > 5 && <p className="mt-1 text-caption text-muted">And {data.total - 5} more. Nothing is sent for you; follow up yourself if you want to.</p>}
      {data.total <= 5 && <p className="mt-1 text-caption text-muted">Nothing is sent for you. Follow up yourself if you want to, then record what happened.</p>}
    </section>
  );
}
