import React, { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, Check, CircleHelp, Rocket } from "lucide-react";
import { applyService } from "../services/applyService.js";
import { CREDIT_COSTS } from "../data/plans.js";

function employerLink(url) {
  try {
    const u = new URL(url);
    return ["https:", "http:"].includes(u.protocol) && !u.username && !u.password ? u : null;
  } catch { return null; }
}

const COST = CREDIT_COSTS.find((item) => item.id === "auto_apply").credits;
const labels = { reading: "Preparing", submitting: "Queued", sending: "Sending", awaiting_answers: "Answer",
  submitted: "Applied", unverified: "Check delivery", failed: "Details", review: "Continue", approved: "Continue" };
const working = new Set(["reading", "sending", "submitting"]);

function newer(record, incoming) {
  return !record?.id || incoming.id > record.id ||
    (incoming.id === record.id && Date.parse(incoming.updatedAt) >= Date.parse(record.updatedAt));
}

export function usePostingApply({ enabled, demo, toast, owner, visible }) {
  const [records, setRecords] = useState({});
  const [launches, setLaunches] = useState({});
  const locks = useRef(new Set());
  const session = useRef(0);
  const watch = useRef(null);
  const timers = useRef(new Set());
  const later = useCallback((fn, ms) => {
    const id = setTimeout(() => { timers.current.delete(id); fn(); }, ms);
    timers.current.add(id);
  }, []);
  useEffect(() => {
    session.current++;
    setRecords({}); setLaunches({}); locks.current.clear();
    const pending = timers.current;
    return () => { session.current++; for (const id of pending) clearTimeout(id); pending.clear(); };
  }, [enabled, demo, owner]);

  const visibleKey = enabled && !demo ? visible.slice(0, 100).join(",") : "";
  useEffect(() => {
    if (!visibleKey) return undefined;
    const controller = new AbortController();
    let timer;
    let request = 0;
    function schedule(ms = 5000) {
      clearTimeout(timer);
      timer = setTimeout(refresh, ms);
    }
    async function refresh() {
      const current = ++request;
      try {
        const { items } = await applyService.postingStatus(visibleKey.split(","), controller.signal);
        if (controller.signal.aborted || current !== request) return;
        setRecords((old) => {
          const next = { ...old };
          for (const d of items) {
            if (next[d.jobId]?.status !== "starting" && newer(next[d.jobId], d)) next[d.jobId] = d;
          }
          return next;
        });
        if (items.some((d) => working.has(d.status))) schedule();
      } catch { if (!controller.signal.aborted && current === request) schedule(10000); }
    }
    watch.current = schedule;
    schedule(150);
    return () => { controller.abort(); watch.current = null; clearTimeout(timer); };
  }, [visibleKey, owner]);
  async function start(job) {
    if (locks.current.has(job.id)) return;
    locks.current.add(job.id);
    const current = session.current;
    const record = (d) => setRecords((old) => ({ ...old, [job.id]: d }));
    record({ status: "starting" });
    try {
      const d = demo ? { status: "reading" } : await applyService.applyForJob({ jobId: job.id });
      if (current !== session.current) return;
      record(d);
      if (!demo) watch.current?.(0);
      if (working.has(d.status)) {
        setLaunches((old) => ({ ...old, [job.id]: true }));
        later(() => setLaunches((old) => ({ ...old, [job.id]: false })), 1200);
        if (demo) later(() => record({ status: "demo_done" }), 1200);
        else toast(`Application started for ${job.title} at ${job.company}.`);
      }
    } catch (err) {
      if (current !== session.current) return;
      record({ status: "error", code: err.code });
      toast(err.message || "Couldn’t start this application. Try again.", "error");
    } finally {
      if (current === session.current) locks.current.delete(job.id);
    }
  }
  return { records, launches, start, enabled, demo };
}

export function PostingApply({ job, flow, applied, openJob }) {
  const d = flow.records[job.id];
  const name = `${job.title} at ${job.company}`;
  const attrs = { className: "posting-apply", onClick: (e) => e.stopPropagation() };
  if (d?.id && labels[d.status]) {
    const label = d.needsCode ? "Enter code" : labels[d.status];
    const Icon = flow.launches[job.id] ? Rocket : d.status === "submitted" ? Check : d.status === "awaiting_answers" ? CircleHelp : ArrowUpRight;
    return <Link {...attrs} to={`/app/apply/${d.id}`} aria-label={`${label} · ${name}`}><Icon />{label}</Link>;
  }
  if (applied || d?.code === "ALREADY_APPLIED" || d?.status === "demo_done") return <span className="posting-apply done"><Check />{d?.status === "demo_done" ? "Demo sent" : "Applied"}</span>;
  if (d?.code === "CONSENT_REQUIRED") return <Link {...attrs} to="/app/apply-settings">Set up Apply</Link>;
  if (d?.code === "INSUFFICIENT_CREDITS" || d?.code === "CREDITS_REQUIRED") return <Link {...attrs} to="/plans">Get credits</Link>;
  const posting = employerLink(job.url);
  const employerOnly = !posting || posting.protocol !== "https:" ||
    /(^|\.)(linkedin\.com|twitter\.com|x\.com|google\.com|facebook\.com)$/.test(posting.hostname);
  if ((!flow.demo && (!flow.enabled || employerOnly)) || ["UNSUPPORTED_PORTAL", "APPLY_UNAVAILABLE"].includes(d?.code)) {
    return posting ? <a {...attrs} href={posting.href} target="_blank" rel="noopener noreferrer"
      aria-label={`Open original posting for ${name}`}>Open site<ArrowUpRight /></a>
      : <button {...attrs} onClick={(e) => { e.stopPropagation(); openJob(job); }}>View job</button>;
  }
  const busy = ["starting", "reading"].includes(d?.status);
  return <button type="button" className="posting-apply ready" disabled={busy} title={flow.demo ? "Simulate an application" : `Apply using your saved profile · ${COST} credits`} aria-label={`${flow.demo ? "Demo apply" : "Apply"} for ${name}${flow.demo ? "" : ` · ${COST} credits`}`}
    onClick={(e) => { e.stopPropagation(); flow.start(job); }}><Rocket />{busy ? "Starting" : flow.demo ? "Try Apply" : `Apply · ${COST}`}</button>;
}
