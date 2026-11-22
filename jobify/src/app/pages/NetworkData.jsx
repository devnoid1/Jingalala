import React, { useEffect, useRef, useState } from "react";
import { ShieldCheck, Trash2 } from "lucide-react";
import { networkService } from "../../services/networkService.js";
import {
  IMPORT_NOTE, WHAT_WE_STORE, deleteAllMessage, deleteSourceMessage, sourceSummary,
} from "../../lib/networkData.js";
import { Badge, Button, ConfirmDialog, Notice } from "../ui.jsx";
import NetworkDownload from "./NetworkDownload.jsx";

const IMPORT_DATE = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" });
const importedOn = (iso) => (iso ? IMPORT_DATE.format(new Date(iso)) : "");

function WhatWeStore() {
  return (
    <details className="mt-4 rounded-lg border border-line p-3">
      <summary className="cursor-pointer text-sm font-medium">What we store</summary>
      <dl className="mt-3 grid gap-3 text-sm">
        {WHAT_WE_STORE.map(({ title, text }) => (
          <div key={title}>
            <dt className="font-medium">{title}</dt>
            <dd className="mt-0.5 text-muted">{text}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}

/**
 * Trust panel for the Network directory: what is stored, one honest row per import (one-time snapshots, never a live
 * connection), and delete controls that say what will happen before it does. `live` is false in the demo: there is no
 * server data then, so only the explanation shows.
 */
export default function NetworkData({ live, revision = 0, onChanged = () => {} }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [confirm, setConfirm] = useState(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");
  const heading = useRef(null);
  const [focusTick, setFocusTick] = useState(0);
  // After a delete the button that was pressed is gone, and the dialog tries to give focus back to it. Moving focus to the
  // panel heading here (an effect runs after the dialog has closed) keeps keyboard and screen-reader users in place.
  useEffect(() => { if (focusTick) heading.current?.focus(); }, [focusTick]);

  useEffect(() => {
    if (!live) return undefined;
    const controller = new AbortController();
    setError("");
    networkService.listSources(1, controller.signal).then((list) => {
      if (!controller.signal.aborted) setData(list);
    }).catch(() => {
      if (!controller.signal.aborted) setError("Couldn’t load your imports.");
    });
    return () => controller.abort();
  }, [live, revision, refresh]);

  async function remove() {
    if (busy || !confirm) return;
    const target = confirm;
    setBusy(true);
    setError("");
    try {
      if (target.type === "all") await networkService.deleteDirectory();
      else await networkService.deleteSource(target.source.id);
      setConfirm(null);
      setDone(target.type === "all" ? "All Network data was deleted." : "The contact source was deleted.");
      onChanged();
      setRefresh((value) => value + 1);
      setFocusTick((value) => value + 1);
    } catch (err) {
      setConfirm(null);
      setError(err.message || "Couldn’t delete that. Nothing was changed. Try again.");
    } finally {
      setBusy(false);
    }
  }

  const sources = data?.items || [];

  return (
    <section aria-labelledby="network-data-title" className="rounded-xl border border-line bg-white p-4 md:p-5">
      <h2 id="network-data-title" ref={heading} tabIndex={-1} className="font-display text-[20px] outline-none">
        Your Network data
      </h2>
      <p className="mt-1 flex items-center gap-2 text-sm text-muted">
        <ShieldCheck aria-hidden="true" className="size-4 shrink-0 text-brand" />
        Private to your account. Delete any of it whenever you like.
      </p>

      <div role="status" aria-live="polite">{done && <Notice className="mt-3 rounded-lg" tone="success">{done}</Notice>}</div>
      {error && (
        <Notice className="mt-3 rounded-lg" tone="danger">
          {error} <Button variant="outline" onClick={() => setRefresh((value) => value + 1)}>Reload</Button>
        </Notice>
      )}

      {live && !data && !error && <Notice className="mt-3 rounded-lg">Loading your imports…</Notice>}
      {live && data?.total === 0 && (
        <p className="mt-3 text-sm text-muted">No contact sources yet.</p>
      )}
      {sources.length > 0 && (
        <>
          <ul className="mt-3 divide-y divide-line">
            {sources.map((source) => (
              <li key={source.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0 flex-1 basis-72">
                  <p className="text-sm font-medium">
                    {sourceSummary(source)} {source.provider !== "manual" && <Badge>One-time import</Badge>}
                  </p>
                  <p className="mt-0.5 text-xs text-muted">{source.provider === "manual"
                    ? "Contacts you entered by hand." : `Imported ${importedOn(source.createdAt)}. ${IMPORT_NOTE}`}</p>
                </div>
                <Button variant="outline" disabled={busy} onClick={() => setConfirm({ type: "source", source })}
                  aria-label={`Delete ${sourceSummary(source)}${source.provider === "manual" ? "" : ` imported ${importedOn(source.createdAt)}`}`}>
                  <Trash2 aria-hidden="true" className="size-4" />{source.provider === "manual" ? "Delete manual entries" : "Delete import"}
                </Button>
              </li>
            ))}
          </ul>
          {data.total > sources.length && (
            <p className="mt-2 text-xs text-muted">Showing the {sources.length} most recent of {data.total} contact sources.</p>
          )}
        </>
      )}
      {live && data && <NetworkDownload />}
      {live && data && (
        <div className="mt-3">
          <Button variant="danger" disabled={busy} onClick={() => setConfirm({ type: "all" })}>
            <Trash2 aria-hidden="true" className="size-4" />Delete all Network data
          </Button>
        </div>
      )}

      <WhatWeStore />

      <ConfirmDialog
        open={Boolean(confirm)}
        title={confirm?.type === "all" ? "Delete all Network data?" : "Delete this contact source?"}
        message={confirm?.type === "all"
          ? deleteAllMessage(data?.total ?? 0)
          : confirm ? deleteSourceMessage(confirm.source, importedOn(confirm.source.createdAt)) : ""}
        confirmLabel={confirm?.type === "all" ? "Delete everything" : "Delete source"}
        onConfirm={remove}
        onClose={() => { if (!busy) setConfirm(null); }}
      />
    </section>
  );
}
