import React, { useState } from "react";
import { Download } from "lucide-react";
import { networkService } from "../../services/networkService.js";
import { CONTACT_HEADER, STEP_HEADER, contactRow, exportName, fetchAll, stepRow, toCsv } from "../../lib/networkExport.js";
import { Button } from "../ui.jsx";

/** "Download your data": two CSV files built in the browser from the owner's own Network data. Changes nothing. */
export default function NetworkDownload() {
  const [busy, setBusy] = useState("");
  const [status, setStatus] = useState({ tone: "", text: "" });

  async function download(kind) {
    if (busy) return;
    setBusy(kind);
    setStatus({ tone: "", text: "Preparing your file…" });
    try {
      const contacts = kind === "contacts";
      const items = await fetchAll((after) => (contacts ? networkService.exportContacts(after) : networkService.exportReferralSteps(after)));
      const csv = toCsv(contacts ? CONTACT_HEADER : STEP_HEADER, items.map(contacts ? contactRow : stepRow));
      // A byte-order mark so spreadsheet apps read names with accents correctly.
      const url = URL.createObjectURL(new Blob(["﻿", csv], { type: "text/csv;charset=utf-8" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = exportName(contacts ? "contacts" : "referral-steps");
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      const noun = contacts ? (items.length === 1 ? "contact" : "contacts") : (items.length === 1 ? "referral step" : "referral steps");
      setStatus({ tone: "", text: `Downloaded ${items.length.toLocaleString("en-US")} ${noun}.` });
    } catch {
      setStatus({ tone: "danger", text: "The download didn’t finish. Check your connection and try again." });
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="mt-4 rounded-lg border border-line p-3">
      <h3 className="text-sm font-semibold">Download your data</h3>
      <p className="mt-1 text-caption text-muted">Your contacts with their notes and tags, and every referral step you recorded, as CSV files.
        They are made in your browser from your own data.</p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <Button size="sm" variant="outline" aria-disabled={Boolean(busy) || undefined} onClick={() => download("contacts")}>
          <Download aria-hidden="true" className="size-4" />{busy === "contacts" ? "Preparing…" : "Contacts (CSV)"}
        </Button>
        <Button size="sm" variant="outline" aria-disabled={Boolean(busy) || undefined} onClick={() => download("steps")}>
          <Download aria-hidden="true" className="size-4" />{busy === "steps" ? "Preparing…" : "Referral steps (CSV)"}
        </Button>
        <span role="status" className={status.tone === "danger" ? "text-sm text-danger-deep" : "text-sm text-muted"}>{status.text}</span>
      </div>
    </div>
  );
}
