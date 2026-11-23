import React, { useEffect, useState } from "react";
import { networkService } from "../../services/networkService.js";
import { mergeSummary } from "../../lib/networkPeople.js";
import { Badge, Button, Notice } from "../ui.jsx";

/**
 * Possible duplicate contacts: same name and employer (a contact with no employer joins when only one employer is known for
 * that name), no conflicting LinkedIn profile. The owner picks the contact to keep
 * and which others to merge into it, and confirms. Merging moves every source record, tag, note and referral step to the
 * kept contact; the kept contact's name, employer and title stay (a blank employer is filled from a merged contact). Nothing is merged without that confirmation.
 */
function Group({ group, onMerged }) {
  const people = group.people;
  const [keep, setKeep] = useState(people[0].id);
  const [chosen, setChosen] = useState(() => new Set(people.slice(1).map((p) => p.id)));
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const merging = people.filter((p) => p.id !== keep && chosen.has(p.id));
  const kept = people.find((p) => p.id === keep);

  function pickKeep(id) {
    setKeep(id);
    setChosen(new Set(people.filter((p) => p.id !== id).map((p) => p.id)));
    setConfirming(false);
  }

  async function merge() {
    setBusy(true);
    setError("");
    try {
      await networkService.mergeContacts(keep, merging.map((p) => p.id));
      onMerged();
    } catch (failure) {
      const text = String(failure?.message || "");
      setError(failure?.status === 409 && text.length < 200 ? text : "Couldn’t merge these contacts. Try again.");
      setConfirming(false);
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="rounded-lg border border-line p-3">
      <fieldset>
        <legend className="text-sm font-semibold">{kept.name}{kept.company && <span className="font-normal text-muted"> · {kept.company}</span>}</legend>
        <ul className="mt-2 grid gap-2">
          {people.map((p) => (
            <li key={p.id} className="flex flex-wrap items-center gap-3 text-sm">
              <label className="flex min-h-11 items-center gap-2">
                <input type="radio" name={`keep-${people[0].id}`} checked={keep === p.id} onChange={() => pickKeep(p.id)} className="accent-brand" />
                Keep this one
              </label>
              {p.id !== keep && (
                <label className="flex min-h-11 items-center gap-2">
                  <input type="checkbox" checked={chosen.has(p.id)} className="accent-brand"
                    onChange={(e) => setChosen((s) => { const n = new Set(s); if (e.target.checked) n.add(p.id); else n.delete(p.id); return n; })} />
                  Merge into it
                </label>
              )}
              <span className="min-w-0 break-words text-muted">{[p.title, p.hasNote && "has a note", p.tags?.length && `${p.tags.length} tag${p.tags.length > 1 ? "s" : ""}`].filter(Boolean).join(" · ") || "No title"}</span>
              {p.id === keep && <Badge tone="success">Kept</Badge>}
            </li>
          ))}
        </ul>
      </fieldset>
      {error && <Notice className="mt-2" tone="danger">{error}</Notice>}
      {!confirming ? (
        <Button className="mt-2" size="sm" variant="outline" aria-disabled={!merging.length || undefined}
          onClick={() => merging.length && setConfirming(true)}>Merge…</Button>
      ) : (
        <div role="group" aria-label="Confirm merge" className="mt-2 rounded-lg bg-cream-2 p-2 text-sm">
          <p>{mergeSummary(kept, merging.length)}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button size="sm" variant="danger" aria-disabled={busy || undefined} onClick={() => !busy && merge()}>{busy ? "Merging…" : "Merge"}</Button>
            <Button size="sm" variant="ghost" onClick={() => setConfirming(false)}>Cancel</Button>
          </div>
        </div>
      )}
    </li>
  );
}

export default function NetworkDuplicates({ onChanged }) {
  const [state, setState] = useState({ status: "loading" });
  const [round, setRound] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setState({ status: "loading" });
    networkService.listDuplicates(controller.signal)
      .then((data) => { if (!controller.signal.aborted) setState({ status: "ready", data }); })
      .catch(() => { if (!controller.signal.aborted) setState({ status: "error" }); });
    return () => controller.abort();
  }, [round]);

  return (
    <div className="mt-3 rounded-lg border border-line p-3">
      <p className="text-sm text-muted">Contacts with the same name and employer (or no employer, when only one employer is known for that name), and no LinkedIn profiles that disagree. Choose which to keep; the
        others’ sources, tags, notes and referral steps move to it.</p>
      {state.status === "loading" && <p className="mt-2 text-sm text-muted">Looking for duplicates…</p>}
      {state.status === "error" && <Notice className="mt-2" tone="warning">Couldn’t load possible duplicates.</Notice>}
      {state.status === "ready" && !state.data.groups.length && <p className="mt-2 text-sm text-muted">No possible duplicates found.</p>}
      {state.status === "ready" && state.data.groups.length > 0 && (
        <ul className="mt-2 grid gap-3">
          {state.data.groups.map((group) => (
            <Group key={group.people.map((p) => p.id).join("-")} group={group}
              onMerged={() => { setRound((r) => r + 1); onChanged?.(); }} />
          ))}
        </ul>
      )}
    </div>
  );
}
