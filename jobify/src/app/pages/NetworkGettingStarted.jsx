import React, { useEffect, useState } from "react";
import { CheckCircle2, Circle } from "lucide-react";
import { Link } from "react-router-dom";
import { networkService } from "../../services/networkService.js";
import { gettingStartedSteps, readDismissed, saveDismissed, showGettingStarted } from "../../lib/networkStart.js";
import { useApp } from "../AppProvider.jsx";
import { Button } from "../ui.jsx";

/** Three self-ticking steps for a new user. Hidden once all are done or dismissed; reads only the user's own counts. */
export default function NetworkGettingStarted({ revision }) {
  const { base } = useApp() || {};
  const [counts, setCounts] = useState(null);
  const [dismissed, setDismissed] = useState(() => readDismissed());

  useEffect(() => {
    if (dismissed) return undefined;
    const controller = new AbortController();
    Promise.all([networkService.listSources(1, controller.signal), networkService.getProgress(controller.signal)])
      .then(([sources, progress]) => { if (!controller.signal.aborted) setCounts({ sources: sources?.total || 0, progress }); })
      .catch(() => { if (!controller.signal.aborted) setCounts(null); });
    return () => controller.abort();
  }, [revision, dismissed]);

  if (!counts) return null;
  const steps = gettingStartedSteps(counts);
  if (!showGettingStarted(steps, dismissed)) return null;
  const goToImport = () => {
    const heading = document.getElementById("network-file-title");
    heading?.scrollIntoView({ behavior: "smooth", block: "start" });
    heading?.setAttribute("tabindex", "-1");
    heading?.focus({ preventScroll: true });
  };
  const action = {
    import: <Button size="sm" variant="outline" onClick={goToImport}>Choose a file</Button>,
    ask: <Link className="text-sm font-medium text-brand underline-offset-2 hover:underline" to={`${base || "/app"}/jobs`}>Go to Jobs</Link>,
    record: <Link className="text-sm font-medium text-brand underline-offset-2 hover:underline" to={`${base || "/app"}/applications`}>Go to Applications</Link>,
  };

  return (
    <section aria-labelledby="network-start-title" className="rounded-xl border border-brand bg-white p-4 md:p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h2 id="network-start-title" className="font-display text-[20px]">Getting started</h2>
        <Button size="sm" variant="ghost" onClick={() => { saveDismissed(); setDismissed(true); }}>Hide</Button>
      </div>
      <ol className="mt-3 grid gap-3 md:grid-cols-3">
        {steps.map((step, index) => (
          <li key={step.id} className="rounded-lg border border-line p-3">
            <p className="flex items-center gap-2 text-sm font-semibold">
              {step.done ? <CheckCircle2 aria-hidden="true" className="size-4 text-brand" /> : <Circle aria-hidden="true" className="size-4 text-muted" />}
              <span>{index + 1}. {step.title}</span>
              <span className="sr-only">{step.done ? "(done)" : "(not done yet)"}</span>
            </p>
            <p className="mt-1 text-caption text-muted">{step.text}</p>
            {!step.done && <div className="mt-2">{action[step.id]}</div>}
          </li>
        ))}
      </ol>
    </section>
  );
}
