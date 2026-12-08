import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ExternalLink, Link2, Send } from "lucide-react";
import { applyService } from "../../services/applyService.js";
import { BUSY, MAX_BATCH_SIZE, PORTAL_NAME, STATUS, isApprovedToSend, linkVerdict } from "../../lib/applyDraft.js";
import SavedPreviewQueue from "../SavedPreviewQueue.jsx";
import { useApp } from "../AppProvider.jsx";
import { Badge, Button, Dialog, Input, Notice, PageHeader, Skeleton } from "../ui.jsx";
import { CREDIT_COSTS } from "../../data/plans.js";

const COST = CREDIT_COSTS.find((c) => c.id === "auto_apply")?.credits;
const when = (iso) => (iso ? new Date(iso).toLocaleDateString(undefined, { dateStyle: "medium" }) : "");
const draftLabel = (draft) => [draft.title, draft.company].filter(Boolean).join(" at ") || `Application ${draft.id}`;
const revisionKey = (draft) => `${draft.id}:${draft.revision}`;

/*
 * Apply from any job link (/app/apply). Paste a posting link: the server names the portal without opening the
 * page (POST /apply/links/check). Greenhouse, Lever and Ashby start a free read and open the review screen;
 * Workday asks for the one approval in a dialog; anything else says so plainly (the server notes the host so
 * the owner can see which portals people need). Below: every application Jingalala read or sent.
 * Mounted only on /app with VITE_AUTO_APPLY on, so /demo never calls the API.
 */
export default function ApplyHubPage() {
  const navigate = useNavigate();
  const { refreshSubscription } = useApp();
  const [url, setUrl] = useState("");
  const [check, setCheck] = useState(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(null);
  const [confirming, setConfirming] = useState(false);
  const [attentionOnly, setAttentionOnly] = useState(false);
  const [drafts, setDrafts] = useState(null);
  const [listError, setListError] = useState(false);
  const [selected, setSelected] = useState([]);
  const [batch, setBatch] = useState(null);
  const [sendingBatch, setSendingBatch] = useState(false);
  const [batchResult, setBatchResult] = useState(null);

  const refreshDrafts = useCallback(async (signal) => {
    try {
      const data = await applyService.drafts(undefined, signal);
      if (signal?.aborted) return;
      setDrafts(data.items || []);
      setListError(false);
    } catch {
      if (!signal?.aborted) setListError(true);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    refreshDrafts(controller.signal);
    return () => controller.abort();
  }, [refreshDrafts]);

  const hasPending = drafts?.some((draft) => BUSY.includes(draft.status));
  useEffect(() => {
    if (!hasPending) return undefined;
    const controller = new AbortController();
    let timer;
    async function poll() {
      await refreshDrafts(controller.signal);
      if (!controller.signal.aborted) timer = window.setTimeout(poll, 4000);
    }
    timer = window.setTimeout(poll, 4000);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [hasPending, refreshDrafts]);

  async function onCheck(e) {
    e.preventDefault();
    if (!url.trim()) return;
    setBusy(true);
    setProblem(null);
    setCheck(null);
    try {
      setCheck(await applyService.checkLink(url.trim()));
    } catch (err) {
      setProblem({ code: err?.code, message: err?.message || "Couldn’t check that link. Try again." });
    } finally {
      setBusy(false);
    }
  }

  async function start() {
    setBusy(true);
    setProblem(null);
    try {
      const draft = check.flow === "one_tap"
        ? await applyService.startWorkdayFromLink(check.url)
        : await applyService.startDraftFromLink(check.url);
      navigate(`/app/apply/${draft.id}`);
    } catch (err) {
      setProblem({ code: err?.code, message: err?.message || "Couldn’t start. Try again." });
    } finally {
      setBusy(false);
      setConfirming(false);
    }
  }

  const attention = (drafts || []).filter((d) => ["review", "approved", "unverified", "failed"].includes(d.status));
  const ready = (drafts || []).filter((draft) => isApprovedToSend(draft));
  const selectedDrafts = ready.filter((draft) => selected.includes(revisionKey(draft)));
  const selectedKeys = selectedDrafts.map(revisionKey);
  const verdict = linkVerdict(check);
  const company = check?.company || "this employer";

  function toggleDraft(draft) {
    const key = revisionKey(draft);
    setSelected(selectedKeys.includes(key) ? selectedKeys.filter((item) => item !== key) : [...selectedKeys, key]);
  }

  async function sendBatch() {
    const { drafts: confirmed, credits } = batch;
    setSendingBatch(true);
    setBatchResult(null);
    try {
      const items = confirmed.map(({ id, revision }) => ({ draftId: id, revision }));
      const result = await applyService.sendDraftBatch(items, credits);
      setBatchResult({
        queued: result.items.filter((item) => item.status === "queued").length,
        started: result.items.filter((item) => item.status === "already_started").length,
        failed: confirmed.filter((draft) => result.items.some(
          (item) => item.draftId === draft.id && item.status === "queue_failed"
        )),
        credits: result.creditsReserved,
      });
      setSelected([]);
      refreshSubscription?.();
    } catch (error) {
      setBatchResult({
        error: error?.status ? error.message : "Couldn’t confirm the queue status. Check your applications for updates.",
      });
    } finally {
      setBatch(null);
      setSendingBatch(false);
      await refreshDrafts();
    }
  }

  return (
    <div>
      <PageHeader icon={Send} title="Apply" />
      <div className="mx-auto max-w-3xl p-4 md:p-6 space-y-6">
        <SavedPreviewQueue drafts={drafts} onPrepared={refreshDrafts} />
        <form onSubmit={onCheck} className="rounded-xl border border-line bg-white p-4 space-y-3">
          <label htmlFor="apply-link" className="block text-small font-medium">Paste a job posting link</label>
          <div className="flex flex-wrap gap-2">
            <Input id="apply-link" type="url" inputMode="url" autoComplete="off" placeholder="https://jobs.lever.co/company/…"
              value={url} onChange={(e) => { setUrl(e.target.value); setCheck(null); }} className="flex-1 min-w-[220px]" maxLength={2000} />
            <Button type="submit" disabled={busy || !url.trim()}><Link2 className="w-4 h-4" />{busy && !check ? "Checking…" : "Check link"}</Button>
          </div>
          <p className="text-caption text-muted">Jingalala fills Greenhouse, Lever, Ashby and Workday forms. Checking a link is free and sends nothing.</p>
          {problem && (
            <p role="alert" className="text-small text-danger-deep">
              {problem.message}{problem.code === "CONSENT_REQUIRED" && <> <Link className="underline" to="/app/apply-settings">Open Apply settings</Link></>}
            </p>
          )}
        </form>

        {verdict && (
          <Notice tone={["linkedin", "unsupported"].includes(verdict.kind) ? "warning" : "info"}>
            <p>{verdict.message}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {verdict.kind === "open" && <Link to={`/app/apply/${check.draftId}`} className="underline font-medium">Open your application</Link>}
              {verdict.kind === "review" && <Button size="sm" disabled={busy} onClick={start}><Send className="w-3.5 h-3.5" />{busy ? "Starting…" : "Fill the form for me"}</Button>}
              {verdict.kind === "one_tap" && <Button size="sm" disabled={busy} onClick={() => setConfirming(true)}><Send className="w-3.5 h-3.5" />Apply for me</Button>}
              {["linkedin", "unsupported"].includes(verdict.kind) && (
                <a href={check.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 underline font-medium">
                  Open the posting<ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
                </a>
              )}
            </div>
          </Notice>
        )}

        <section>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-small font-medium">Your applications</h2>
            <label className="flex items-center gap-2 text-small">
              <input type="checkbox" checked={attentionOnly} onChange={(e) => setAttentionOnly(e.target.checked)} />
              Needs attention ({attention.length})
            </label>
          </div>
          {listError && (
            <Notice tone="warning" className="mb-3">
              <button type="button" className="underline" onClick={() => refreshDrafts()}>Retry loading applications</button>
            </Notice>
          )}
          {ready.length > 0 && (
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-white p-4">
              <div>
                <p className="text-small font-medium">{ready.length} approved {ready.length === 1 ? "application" : "applications"} ready</p>
                <p className="mt-0.5 text-caption text-muted">Select up to {MAX_BATCH_SIZE} to send together.</p>
              </div>
              {selectedDrafts.length > 0 && (
                <div className="flex flex-wrap items-center gap-2">
                  <Button variant="ghost" size="sm" onClick={() => setSelected([])}>Clear selection</Button>
                  <Button size="sm" onClick={() => {
                    setBatchResult(null);
                    setBatch({ drafts: selectedDrafts, credits: selectedDrafts.reduce((sum, draft) => sum + draft.cost, 0) });
                  }}>
                    Review send · {selectedDrafts.length}
                  </Button>
                </div>
              )}
            </div>
          )}
          {batchResult && (
            <Notice tone={batchResult.error || batchResult.failed?.length ? "warning" : "success"} className="mb-3">
              <div role="status">
                {batchResult.error ? <p>{batchResult.error}</p> : (
                  <>
                    {batchResult.queued > 0 && <p>{batchResult.queued} queued · {batchResult.credits} credits reserved</p>}
                    {batchResult.started > 0 && <p>{batchResult.started} already queued or processed.</p>}
                    {batchResult.failed.length > 0 && (
                      <>
                        <p>Couldn’t queue these applications. Their credits were returned.</p>
                        <ul className="list-disc pl-5">
                          {batchResult.failed.map((draft) => <li key={draft.id}><Link className="underline" to={`/app/apply/${draft.id}`}>{draftLabel(draft)}</Link></li>)}
                        </ul>
                      </>
                    )}
                  </>
                )}
              </div>
            </Notice>
          )}
          {attentionOnly && drafts?.length > 0 && !attention.length && <p className="text-small text-muted">You’re caught up.</p>}
          {drafts === null ? !listError && <Skeleton className="h-24" />
            : drafts.length === 0 ? <p className="text-small text-muted">None yet. Paste a link above, or use “Apply with Jingalala” on a job.</p>
              : (
                <ul className="divide-y divide-line rounded-xl border border-line bg-white">
                  {(attentionOnly ? attention : drafts).map((d) => (
                    <li key={d.id} className="flex items-stretch hover:bg-cream-2">
                      {isApprovedToSend(d) && (
                        <label className="flex min-w-11 cursor-pointer items-center justify-center pl-2">
                          <input type="checkbox" className="h-4 w-4 accent-brand"
                            aria-label={`Select ${draftLabel(d)}`}
                            checked={selectedKeys.includes(revisionKey(d))}
                            disabled={!selectedKeys.includes(revisionKey(d)) && selectedKeys.length >= MAX_BATCH_SIZE}
                            onChange={() => toggleDraft(d)} />
                        </label>
                      )}
                      <Link to={`/app/apply/${d.id}`} className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3 max-md:min-h-11">
                        <span className="font-medium">{d.company || "Employer"}</span>
                        <span className="text-small text-muted">{d.title || ""}</span>
                        <span className="ml-auto text-caption text-muted">{when(d.submittedAt || d.createdAt)}</span>
                        {d.status === "review" && d.missing?.length > 0 && <span className="text-caption">{d.missing.length} required</span>}
                        <Badge tone={STATUS[d.status]?.tone}>{STATUS[d.status]?.label || d.status}</Badge>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
        </section>
      </div>

      {batch && (
        <Dialog open onClose={() => { if (!sendingBatch) setBatch(null); }}
          title={`Send ${batch.drafts.length} approved ${batch.drafts.length === 1 ? "application" : "applications"}?`} width={500}
          footer={<><Button variant="outline" disabled={sendingBatch} onClick={() => setBatch(null)}>Back</Button>
            <Button disabled={sendingBatch} onClick={sendBatch}>{sendingBatch ? "Queueing…" : `Confirm send · ${batch.credits} credits`}</Button></>}>
          <ol className="max-h-64 divide-y divide-line overflow-auto text-small">
            {batch.drafts.map((draft) => (
              <li key={draft.id} className="flex justify-between gap-3 py-2">
                <span>{draftLabel(draft)} <span className="text-muted">· {PORTAL_NAME[draft.portal] || draft.portal}</span></span>
                <span className="shrink-0 text-muted">{draft.cost} credits</span>
              </li>
            ))}
          </ol>
          <p className="mt-3 text-small text-muted">Each application uses the answers and résumé you approved. If a form changes, that application goes back for review and its credits are returned.</p>
        </Dialog>
      )}

      {check?.flow === "one_tap" && (
        <Dialog open={confirming} onClose={() => setConfirming(false)} title={`Apply to ${company}?`} width={460}
          footer={<><Button variant="outline" onClick={() => setConfirming(false)}>Not yet</Button><Button disabled={busy} onClick={start}>{busy ? "Starting…" : "Yes, apply for me"}</Button></>}>
          <div className="space-y-2 text-ui text-ink-2">
            <p>Jingalala will create or use your {company} Workday login (with your Jingalala inbox address), fill every page with your profile and saved answers, and submit. You won’t be asked to review each page.</p>
            <p>We’ll email you that your application is being submitted, and again when it’s done. If a question has no answer, or a page asks you to accept an agreement, we stop before saving that page and ask you.</p>
            <p>This uses {COST} credits. If it isn’t submitted, or we can’t confirm it arrived, the credits come back.</p>
          </div>
        </Dialog>
      )}
    </div>
  );
}
