import React, { useCallback, useEffect, useRef, useState } from "react";
import { Copy, Check, Linkedin, Loader2, Search, ShieldAlert } from "lucide-react";
import { contactService } from "../services/contactService.js";
import { isLive } from "../lib/apiClient.js";
import { useApp } from "./AppProvider.jsx";
import { Avatar, Badge, Button } from "./ui.jsx";

const POLL_MS = 2500;
const POLL_MAX = 40; // ~100 s; the server fails and refunds a stuck lookup on its own

const SOURCE = { founders_db: "Founder database", company_site: "Company website" };
const EMAIL = {
  verified: { label: "Verified", tone: "text-[#13A875] border-[#BDE8D6]" },
  on_file: { label: "On file", tone: "text-[#444] border-[#E7E7E7]" },
  published: { label: "Published by the company", tone: "text-[#13A875] border-[#BDE8D6]" },
  guessed: { label: "Guessed · unverified", tone: "text-[#B25E00] border-[#F3DFAE]" },
};

function EmailLine({ contact }) {
  const [copied, setCopied] = useState(false);
  if (!contact.email) return <p className="text-[12px] text-[#888]">No email found for this person.</p>;
  const meta = EMAIL[contact.emailStatus] || EMAIL.on_file;
  const copy = async (text) => {
    try { await navigator.clipboard.writeText(text); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch { /* clipboard blocked: the address is still selectable */ }
  };
  return (
    <div className="mt-1.5">
      <div className="flex items-center gap-2 flex-wrap">
        <span className="font-mono text-[12.5px] select-all break-all">{contact.email}</span>
        <Badge className={`border bg-white ${meta.tone}`}>{meta.label}</Badge>
        <button type="button" onClick={() => copy(contact.email)} aria-label={`Copy email for ${contact.name}`}
          className="inline-flex items-center gap-1 text-[12px] text-[#444] hover:text-[#161616]">
          {copied ? <><Check className="w-3.5 h-3.5 text-[#13A875]" />Copied</> : <><Copy className="w-3.5 h-3.5" />Copy</>}
        </button>
      </div>
      {contact.emailStatus === "guessed" && contact.emailAlternatives?.length > 0 && (
        <p className="mt-1 text-[11.5px] text-[#888]">Other pattern: <span className="font-mono">{contact.emailAlternatives.join(", ")}</span></p>
      )}
    </div>
  );
}

/** "Reach the hiring team" for one job: finds the founder / CTO / engineering manager. Costs credits once per job. */
export default function ContactFinder({ job }) {
  const { plan, credits, toast, spendCredits } = useApp();
  const [state, setState] = useState(null); // Lookup | null while loading
  const [busy, setBusy] = useState(false);
  const alive = useRef(true);
  const refundSeen = useRef(new Set()); // refunded lookups whose balance has already been refetched
  const cost = state?.creditCost ?? contactService.cost;

  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  const poll = useCallback(async (jobId, tries = 0) => {
    if (!alive.current) return;
    try {
      const s = await contactService.get(jobId);
      if (!alive.current) return;
      setState(s);
      if (s.status === "queued" || s.status === "running") {
        if (tries < POLL_MAX) setTimeout(() => poll(jobId, tries + 1), POLL_MS);
      } else if (s.refunded && s.id !== undefined && !refundSeen.current.has(s.id)) {
        refundSeen.current.add(s.id);
        spendCredits(0); // credits came back: refetch the balance, once
      }
    } catch { /* keep the last state; the user can reopen the job */ }
  }, [spendCredits]);

  useEffect(() => { setState(null); setBusy(false); poll(job.id); }, [job.id, poll]);

  const start = async () => {
    if (credits < cost) return toast(plan ? "Not enough AI credits this month." : "Choose a plan to get AI credits.", "error");
    setBusy(true);
    try {
      const s = await contactService.start(job.id);
      setState(s);
      spendCredits(cost); // live: refetches the server balance; demo: local decrement
      if (s.status === "queued" || s.status === "running") poll(job.id);
    } catch (e) {
      if (e?.status === 402) toast(plan ? "Not enough AI credits this month." : "Choose a plan to get AI credits.", "error");
      else toast(e?.message || "Couldn't start the lookup. You weren't charged.", "error");
    } finally {
      setBusy(false);
    }
  };

  const working = busy || state?.status === "queued" || state?.status === "running";
  return (
    <section aria-label="Reach the hiring team" className="rounded-xl border border-[#E7E7E7] p-4">
      <h3 className="text-[13px] font-semibold flex items-center gap-1.5"><Search className="w-3.5 h-3.5" />Reach the hiring team</h3>

      {!state && <p className="mt-2 text-[12.5px] text-[#888]">Checking…</p>}

      {state && (state.status === "none" || state.status === "failed") && !working && (
        <>
          <p className="mt-1.5 text-[12.5px] text-[#626262]">
            Find the founder, CTO or engineering manager at {job.company}, with an email where one is published or a clearly marked guess.
            {" "}Costs {cost} AI credits for this job, and they are refunded if we find no one.
          </p>
          {state.status === "failed" && <p role="alert" className="mt-2 text-[12.5px] text-[#DC4C5C]">{state.error}</p>}
          <Button className="mt-3" size="sm" onClick={start} disabled={working}>{`Find contacts · ${cost} credits`}</Button>
        </>
      )}

      {working && (
        <p role="status" className="mt-2 text-[12.5px] text-[#626262] flex items-center gap-2"><Loader2 className="w-4 h-4 animate-spin" />Searching public sources for {job.company}…</p>
      )}

      {state?.status === "done" && !working && (state.contacts?.length ? (
        <ul className="mt-3 flex flex-col gap-3">
          {state.contacts.map((c) => (
            <li key={`${c.name}-${c.title}`} className="flex gap-3">
              <Avatar label={c.name[0]} size={34} />
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-[13.5px] font-medium">{c.name}</span>
                  <span className="text-[12.5px] text-[#626262]">{c.title}</span>
                  {c.linkedin && <a href={c.linkedin} target="_blank" rel="noopener noreferrer" aria-label={`${c.name} on LinkedIn`} className="text-[#0A66C2]"><Linkedin className="w-3.5 h-3.5" /></a>}
                </div>
                <p className="text-[11.5px] text-[#888]">
                  {SOURCE[c.source] || "Public source"}
                  {c.sourceUrl && <> · <a href={c.sourceUrl} target="_blank" rel="noopener noreferrer" className="underline">page</a></>}
                </p>
                <EmailLine contact={c} />
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-2 text-[12.5px] text-[#626262]">
          We couldn't find a published founder, CTO or engineering manager for {job.company}.
          {state.refunded ? ` Your ${state.creditsCharged} credits were refunded.` : ""} Try the Founders page, or reach the team through the application itself.
        </p>
      ))}

      {state?.status === "done" && state.contacts?.length > 0 && (
        <p className="mt-3 text-[11.5px] text-[#888] flex items-start gap-1.5"><ShieldAlert className="w-3.5 h-3.5 mt-0.5 shrink-0" />
          Emails marked “guessed” follow a common pattern and are not confirmed. Check before you send. Jingalala never sends email for you{isLive() ? "" : " (demo data)"}.
        </p>
      )}
    </section>
  );
}
