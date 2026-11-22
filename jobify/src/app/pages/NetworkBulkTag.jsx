import React, { useState } from "react";
import { networkService } from "../../services/networkService.js";
import { bulkTagResult } from "../../lib/networkPeople.js";
import { Button } from "../ui.jsx";

/** "Tag selected": add or remove one tag on the contacts the user ticked. Shows what happened, including any skipped. */
export default function NetworkBulkTag({ selected, onDone, onClear }) {
  const [label, setLabel] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState({ tone: "", text: "" });
  const ids = [...selected];

  async function run(kind) {
    const tag = label.replace(/\s+/g, " ").trim();
    if (busy || !tag) return;
    setBusy(true);
    let result;
    try {
      result = await networkService.bulkTag(ids, kind === "add" ? { add: tag } : { remove: tag });
    } catch {
      setStatus({ tone: "danger", text: "That didn’t save. Try again." });
      return;
    } finally {
      setBusy(false);
    }
    setStatus({ tone: "", text: bulkTagResult(kind, tag, result) });
    onDone();                                     // refreshing the list is separate: its failure is not a failed save
  }

  return (
    <div role="group" aria-label="Tag selected contacts" className="mt-3 flex flex-wrap items-end gap-2 rounded-lg border border-line bg-cream p-3">
      <p className="w-full text-sm font-medium">{ids.length === 1 ? "1 contact selected" : `${ids.length} contacts selected`}</p>
      <label className="grid gap-1 text-sm">Tag
        <input value={label} maxLength={40} onChange={(e) => { setLabel(e.target.value); setStatus({ tone: "", text: "" }); }}
          placeholder="College friend" className="rounded-lg border border-line bg-white px-3 py-2" />
      </label>
      <Button size="sm" aria-disabled={busy || !label.trim() || undefined} onClick={() => run("add")}>Add tag</Button>
      <Button size="sm" variant="outline" aria-disabled={busy || !label.trim() || undefined} onClick={() => run("remove")}>Remove tag</Button>
      <Button size="sm" variant="ghost" onClick={onClear}>Clear selection</Button>
      <span role="status" className={status.tone === "danger" ? "w-full text-sm text-danger-deep" : "w-full text-sm text-muted"}>{status.text}</span>
    </div>
  );
}
