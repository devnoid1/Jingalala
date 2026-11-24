import React, { useEffect, useState } from "react";
import { Building2 } from "lucide-react";
import { Link } from "react-router-dom";
import { networkService } from "../../services/networkService.js";
import { pastEmployerNote } from "../../lib/networkKnown.js";
import { useApp } from "../AppProvider.jsx";
import { Badge, Button, Notice } from "../ui.jsx";

/**
 * People from companies on your résumé (NET-18). A match on employer names only: the page says it does not mean you worked
 * together. Loads when opened, reads the user's own résumé and contacts, and changes nothing.
 */
export default function NetworkPastEmployers({ revision }) {
  const { base } = useApp() || {};
  const [open, setOpen] = useState(false);
  const [state, setState] = useState({ status: "idle" });

  useEffect(() => {
    if (!open) return undefined;
    const controller = new AbortController();
    setState({ status: "loading" });
    networkService.pastEmployers(controller.signal)
      .then((data) => { if (!controller.signal.aborted) setState({ status: "ready", data }); })
      .catch(() => { if (!controller.signal.aborted) setState({ status: "error" }); });
    return () => controller.abort();
  }, [open, revision]);

  const data = state.data;
  return (
    <section aria-labelledby="past-employers-title" className="rounded-xl border border-line bg-white p-4 md:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="past-employers-title" className="flex items-center gap-2 font-display text-[20px]">
          <Building2 aria-hidden="true" className="size-5 text-brand" />People from companies on your résumé
        </h2>
        <Button variant="outline" aria-expanded={open} aria-controls="past-employers-panel" onClick={() => setOpen(!open)}>
          {open ? "Hide" : "Show"}
        </Button>
      </div>
      <div id="past-employers-panel" hidden={!open} className="mt-3 grid gap-3">
        <p className="text-small text-muted">
          Saved contacts whose employer, now or in an earlier import, matches a company on your résumé. It only means the names
          match. It doesn’t mean you worked there at the same time.
        </p>
        {state.status === "loading" && <p className="text-small text-muted">Looking…</p>}
        {state.status === "error" && <Notice tone="warning">Couldn’t load this. Try again later.</Notice>}
        {state.status === "ready" && !data.hasResume && (
          <Notice>Add your roles to your résumé profile to see people from those companies. <Link className="underline" to={`${base || "/app"}/resume`}>Open your résumé</Link></Notice>
        )}
        {state.status === "ready" && data.hasResume && !data.employers.length && (
          <p className="text-small text-muted">None of your saved contacts list a company from your résumé.</p>
        )}
        {state.status === "ready" && data.employers.map((employer) => (
          <div key={employer.company} className="rounded-lg border border-line p-3">
            <h3 className="text-small font-semibold">{employer.company}{employer.dates && <span className="font-normal text-muted"> · on your résumé, {employer.dates}</span>}</h3>
            <ul className="mt-2 divide-y divide-line">
              {employer.people.map((person) => (
                <li key={person.id} className="py-2">
                  <p className="break-words text-small font-medium">{person.name}</p>
                  {(person.title || person.company) && <p className="break-words text-caption text-muted">{[person.title, person.company].filter(Boolean).join(" at ")}</p>}
                  <p className="text-caption text-muted">{pastEmployerNote(person.seenAt, employer.company)}</p>
                  {person.tags?.length > 0 && <div className="mt-1 flex flex-wrap gap-1">{person.tags.map((tag) => <Badge key={tag}>{tag}</Badge>)}</div>}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}
