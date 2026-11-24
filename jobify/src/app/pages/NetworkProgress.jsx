import React, { useEffect, useState } from "react";
import { TrendingUp } from "lucide-react";
import { networkService } from "../../services/networkService.js";
import { progressStats } from "../../lib/networkKnown.js";

/** The owner's own referral counts, per application, from what they recorded. Hidden when there's nothing to show yet. */
export default function NetworkProgress({ revision }) {
  const [data, setData] = useState(null);

  useEffect(() => {
    const controller = new AbortController();
    networkService.getProgress(controller.signal)
      .then((result) => { if (!controller.signal.aborted) setData(result); })
      .catch(() => { if (!controller.signal.aborted) setData(null); });
    return () => controller.abort();
  }, [revision]);

  const stats = progressStats(data);
  if (!stats) return null;
  return (
    <section aria-labelledby="referral-progress-title" className="rounded-xl border border-line bg-white p-4 md:p-5">
      <h2 id="referral-progress-title" className="flex items-center gap-2 font-display text-[20px]">
        <TrendingUp aria-hidden="true" className="size-5 text-brand" />Your referral progress
      </h2>
      <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {stats.map(({ label, value }) => (
          <div key={label} className="rounded-lg border border-line p-3">
            <dt className="text-caption text-muted">{label}</dt>
            <dd className="mt-1 font-display text-[22px] font-semibold">{value.toLocaleString("en-US")}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-2 text-caption text-muted">Counted per application from the steps you recorded. An interview after a request doesn’t
        mean the referral caused it.</p>
    </section>
  );
}
