import React, { useEffect, useState } from "react";
import { networkService } from "../../services/networkService.js";
import { Button, Notice } from "../ui.jsx";

/** Rename a tag everywhere (renaming to an existing tag merges them) or remove it from every contact. Contacts stay. */
function TagRow({ tag, onChanged }) {
  const [mode, setMode] = useState("view");            // view | rename | delete
  const [label, setLabel] = useState(tag.label);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function act(call) {
    setBusy(true);
    setError("");
    try {
      await call();
      setMode("view");
      onChanged();
    } catch (failure) {
      setError(failure?.status === 422 ? "Use 1 to 40 characters." : "That didn’t save. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="py-2">
      {mode === "view" && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="min-w-0 break-words text-sm">{tag.label} <span className="text-muted">· {tag.contacts === 1 ? "1 contact" : `${tag.contacts} contacts`}</span></span>
          <span className="flex gap-1">
            <Button size="sm" variant="ghost" aria-label={`Rename ${tag.label}`} onClick={() => setMode("rename")}>Rename</Button>
            <Button size="sm" variant="ghost" aria-label={`Delete ${tag.label}`} onClick={() => setMode("delete")}>Delete</Button>
          </span>
        </div>
      )}
      {mode === "rename" && (
        <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); if (!busy && label.trim()) act(() => networkService.renameTag(tag.key, label.trim())); }}>
          <label className="grid gap-1 text-sm">New name for “{tag.label}”
            <input autoFocus value={label} maxLength={40} onChange={(e) => setLabel(e.target.value)} className="rounded-lg border border-line px-3 py-2" />
          </label>
          <Button size="sm" type="submit" aria-disabled={busy || !label.trim() || undefined}>Save</Button>
          <Button size="sm" variant="ghost" onClick={() => { setMode("view"); setLabel(tag.label); }}>Cancel</Button>
          <p className="w-full text-caption text-muted">If you use the name of another tag, the two are merged.</p>
        </form>
      )}
      {mode === "delete" && (
        <div role="group" aria-label={`Delete ${tag.label}`} className="rounded-lg bg-cream-2 p-2 text-sm">
          <p>Remove “{tag.label}” from {tag.contacts === 1 ? "1 contact" : `${tag.contacts} contacts`}? The contacts stay.</p>
          <div className="mt-2 flex gap-2">
            <Button size="sm" variant="danger" aria-disabled={busy || undefined} onClick={() => !busy && act(() => networkService.deleteTag(tag.key))}>Remove tag</Button>
            <Button size="sm" variant="ghost" onClick={() => setMode("view")}>Cancel</Button>
          </div>
        </div>
      )}
      {error && <Notice className="mt-1" tone="danger">{error}</Notice>}
    </li>
  );
}

export default function NetworkTagManager({ revision, onChanged }) {
  const [state, setState] = useState({ status: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    networkService.listTags(controller.signal)
      .then((data) => { if (!controller.signal.aborted) setState({ status: "ready", items: data.items || [] }); })
      .catch(() => { if (!controller.signal.aborted) setState({ status: "error" }); });
    return () => controller.abort();
  }, [revision]);

  return (
    <div className="mt-3 rounded-lg border border-line p-3">
      {state.status === "loading" && <p className="text-sm text-muted">Loading tags…</p>}
      {state.status === "error" && <Notice tone="warning">Couldn’t load your tags.</Notice>}
      {state.status === "ready" && !state.items.length && <p className="text-sm text-muted">You haven’t tagged anyone yet.</p>}
      {state.status === "ready" && state.items.length > 0 && (
        <ul aria-label="Your tags" className="divide-y divide-line">
          {state.items.map((tag) => <TagRow key={tag.key} tag={tag} onChanged={onChanged} />)}
        </ul>
      )}
    </div>
  );
}
