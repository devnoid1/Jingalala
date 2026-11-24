import React, { useEffect, useRef, useState } from "react";
import { networkService } from "../../services/networkService.js";
import { Badge, Button, Notice } from "../ui.jsx";
import { RequestDraft } from "./NetworkReferral.jsx";
import { AddContactForm, ContactNotes } from "./NetworkContactDetails.jsx";
import NetworkDuplicates from "./NetworkDuplicates.jsx";
import NetworkBulkTag from "./NetworkBulkTag.jsx";
import NetworkTagManager from "./NetworkTagManager.jsx";
import { FUNCTION_LABELS, LEVEL_LABELS, inferredText } from "../../lib/networkPeople.js";

const PAGE_SIZE = 10;
const SOURCE_LABELS = new Map([["csv", "CSV import"], ["linkedin", "LinkedIn export"], ["google", "Google Contacts"], ["outlook", "Outlook contacts"], ["vcard", "vCard file"], ["manual", "Added by you"]]);
const SOURCE_DATE = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeZone: "UTC" });
const IMPORT_DATE = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

const EMPTY_FILTERS = { search: "", company: "", source: null, tag: "", function: null, level: null, sort: "name" };

function useContactPage(page, revision, personId = null, filters = EMPTY_FILTERS) {
  const [state, setState] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const key = JSON.stringify([page, revision, personId, attempt, filters]);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    const query = { page, pageSize: PAGE_SIZE };
    const request = personId === null
      ? networkService.listContacts(query, signal, filters)
      : networkService.getContact(personId, query, signal);
    request.then((data) => {
      if (!signal.aborted) setState({ key, data });
    }).catch(() => {
      if (!signal.aborted) setState({ key, error: true });
    });
    return () => controller.abort();
  }, [key, page, personId, filters]);

  return { result: state?.key === key ? state : null, retry: () => setAttempt((value) => value + 1) };
}

function Pager({ data, page, setPage, label }) {
  const last = Math.max(1, Math.ceil(data.total / data.pageSize));
  if (last === 1 && page === 1) return null;
  return (
    <nav aria-label={label} className="mt-3 flex flex-wrap items-center gap-3">
      <Button size="sm" variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button>
      <span className="text-sm text-muted">Page {page} of {Math.max(last, page)}</span>
      <Button size="sm" variant="outline" disabled={page >= last} onClick={() => setPage(page + 1)}>Next</Button>
    </nav>
  );
}

function ContactSources({ personId, revision }) {
  const [page, setPage] = useState(1);
  const { result, retry } = useContactPage(page, revision, personId);
  if (!result) return <Notice>Loading contact sources…</Notice>;
  if (result.error) return <Notice tone="danger">Couldn’t load contact sources. <Button variant="outline" onClick={retry}>Retry</Button></Notice>;
  const { evidence } = result.data;

  return (
    <>
      {evidence.total === 0 && <p className="text-sm text-muted">This contact has no source records.</p>}
      <ul className="space-y-3" aria-label="Contact source records">
        {evidence.items.map((row) => (
          <li key={row.id} className="rounded-lg border border-line bg-white p-3">
            <Badge>{SOURCE_LABELS.get(row.sourceProvider) || "Contact import"}</Badge>
            <p className="mt-2 break-words text-sm font-medium">{row.name}</p>
            {(row.title || row.company) && <p className="break-words text-sm text-muted">{[row.title, row.company].filter(Boolean).join(" at ")}</p>}
            <dl className="mt-2 grid gap-2 text-xs sm:grid-cols-2">
              <div>
                <dt className="text-muted">{row.kind === "connection" ? "Connected on" : "Source date"}</dt>
                <dd>{row.observedAt ? <time dateTime={row.observedAt.slice(0, 10)}>{SOURCE_DATE.format(new Date(row.observedAt))}</time> : "Date unavailable"}</dd>
              </div>
              <div>
                <dt className="text-muted">Imported</dt>
                <dd><time dateTime={row.importedAt}>{IMPORT_DATE.format(new Date(row.importedAt))}</time></dd>
              </div>
            </dl>
          </li>
        ))}
      </ul>
      <Pager data={evidence} page={page} setPage={setPage} label="Contact sources pages" />
    </>
  );
}

function PrivateAliases({ onChanged }) {
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(null);
  const firstEmployer = useRef(null);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setError("");
    networkService.listAliases(page, controller.signal).then((list) => {
      if (controller.signal.aborted) return;
      if (page > 1 && !list.items.length) setPage(page - 1);
      else setData(list);
    }).catch(() => {
      if (!controller.signal.aborted) setError("Couldn’t load your aliases.");
    });
    return () => controller.abort();
  }, [page, refresh]);

  async function change(operation, action) {
    if (busy) return;
    setBusy(operation);
    setError("");
    try {
      await action();
      onChanged();
      setRefresh((value) => value + 1);
    } catch (err) {
      setError(err.message || "Couldn’t update your aliases.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="mt-3 rounded-lg border border-line p-3">
      <p className="text-sm text-muted">Link two employer names for searches in your private directory.</p>
      <form className="my-3 flex flex-wrap items-end gap-3" onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const values = new FormData(form);
        change("save", async () => {
          await networkService.saveAlias(values.get("first"), values.get("second"));
          form.reset();
          setPage(1);
        });
      }}>
        {["first", "second"].map((key) => <label key={key} className="grid gap-1 text-sm">
          {key === "first" ? "First employer name" : "Other employer name"}
          <input ref={key === "first" ? firstEmployer : undefined} className="rounded-lg border border-line px-3 py-2"
            name={key} required maxLength={255} disabled={busy === "save"} />
        </label>)}
        <Button type="submit" disabled={Boolean(busy)}>Save alias</Button>
      </form>
      {error && <Notice tone="danger">{error} <Button variant="outline" onClick={() => setRefresh((value) => value + 1)}>Reload</Button></Notice>}
      {!data && !error && <Notice>Loading aliases…</Notice>}
      {data?.total === 0 && <p className="text-sm text-muted">No private aliases saved.</p>}
      {data && <>
        <ul className="divide-y divide-line">{data.items.map((item) => <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
          <span className="break-words text-sm">{item.first} · {item.second}</span>
          <Button variant="ghost" aria-disabled={Boolean(busy)} className="aria-disabled:opacity-50"
            aria-label={`Remove alias for ${item.first} and ${item.second}`} onClick={(event) => {
              const button = event.currentTarget;
              change("remove", async () => {
                await networkService.removeAlias(item.id);
                if (document.activeElement === button) firstEmployer.current?.focus();
              });
            }}>Remove</Button>
        </li>)}</ul>
        <Pager data={data} page={page} setPage={setPage} label="Private alias pages" />
      </>}
    </div>
  );
}

export default function NetworkContacts({ revision, referral = null, onChanged = () => {} }) {
  const [page, setPage] = useState(1);
  const [expanded, setExpanded] = useState(null);
  const [draftFor, setDraftFor] = useState(null);
  const form = useRef(null);
  const hadReferral = useRef(false);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [manageAliases, setManageAliases] = useState(false);
  const [adding, setAdding] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const [managingTags, setManagingTags] = useState(false);
  const [selected, setSelected] = useState(() => new Set());
  const toggle = (id) => setSelected((current) => {
    const next = new Set(current);
    if (next.has(id)) next.delete(id); else if (next.size < 100) next.add(id);
    return next;
  });
  const [localRevision, setLocalRevision] = useState(0);
  const [tagList, setTagList] = useState([]);
  const [tagRevision, setTagRevision] = useState(0);
  // A saved note or tag updates its row in place, so the open panel (and its "Saved." message and focus) stays put.
  const [edits, setEdits] = useState({});
  const { result, retry } = useContactPage(page, `${revision}:${localRevision}`, null, filters);
  useEffect(() => {
    const controller = new AbortController();
    networkService.listTags(controller.signal).then((data) => { if (!controller.signal.aborted) setTagList(data.items || []); }).catch(() => {});
    return () => controller.abort();
  }, [revision, localRevision, tagRevision]);
  const changed = () => { setEdits({}); setLocalRevision((value) => value + 1); onChanged(); };
  const edited = (saved) => {
    setEdits((current) => ({ ...current, [saved.id]: saved }));
    setTagRevision((value) => value + 1);
    onChanged();
  };
  // A job or application was opened from Jobs/Applications: start with its employer (and its aliases) in the company
  // filter. The form is uncontrolled, so its fields are set directly; "Clear" still resets them to empty.
  const referralKey = referral ? `${referral.jobId ?? ""}:${referral.applicationId ?? ""}` : "";
  useEffect(() => {
    if (!referralKey && !hadReferral.current) return;
    hadReferral.current = Boolean(referralKey);
    const company = referral?.company || "";
    const fields = form.current?.elements;
    if (fields) {
      fields.search.value = "";
      fields.company.value = company;
      fields.aliases.checked = Boolean(company);
      fields.source.value = "";
      if (fields.sort) fields.sort.value = "name";
    }
    setFilters(company ? { ...EMPTY_FILTERS, company, includeAliases: true } : EMPTY_FILTERS);
    setPage(1);
    setExpanded(null);
    setDraftFor(null);
  }, [referralKey]); // eslint-disable-line react-hooks/exhaustive-deps

  function apply(search, company, source, includeAliases = false, extra = {}) {
    setSelected(new Set());
    setFilters({ search: search.trim(), company: company.trim(), source: source || null, includeAliases,
      tag: extra.tag || "", function: extra.function || null, level: extra.level || null, sort: extra.sort || "name" });
    setPage(1);
    setExpanded(null);
  }
  const data = result?.data;
  let status = "";
  if (!result) {
    status = "Loading saved contacts…";
  } else if (data?.total === 0) {
    status = filters.search || filters.company || filters.source || filters.tag || filters.function || filters.level
      ? "No saved contacts match these filters." : "Imported contacts and contacts you add will appear here.";
  } else if (data) {
    status = data.total.toLocaleString() + (data.total === 1 ? " contact found." : " contacts found.");
  }

  return (
    <section aria-labelledby="network-contacts-title" className="rounded-xl border border-line bg-white p-4 md:p-5">
      <h2 id="network-contacts-title" className="font-display text-[20px]">Saved contacts</h2>
      <form ref={form} role="search" aria-label="Search saved contacts" className="mt-3 flex flex-wrap items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          const values = new FormData(event.currentTarget);
          apply(values.get("search"), values.get("company"), values.get("source"), values.has("aliases"),
            { tag: values.get("tag"), function: values.get("function"), level: values.get("level"), sort: values.get("sort") });
        }}
        onReset={() => apply("", "", null)}>
        <label className="grid gap-1 text-sm">Name, company, title or note
          <input name="search" type="search" maxLength={120} className="rounded-lg border border-line px-3 py-2" />
        </label>
        <label className="grid gap-1 text-sm">Company name or website domain
          <input name="company" maxLength={255} className="rounded-lg border border-line px-3 py-2" />
        </label>
        <label className="flex min-h-10 items-center gap-2 text-sm">
          <input type="checkbox" name="aliases" />Include aliases in the company filter
        </label>
        <label className="grid gap-1 text-sm">Import source
          <select name="source" className="rounded-lg border border-line px-3 py-2">
            <option value="">All sources</option>
            {Array.from(SOURCE_LABELS, ([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">Tag
          <select name="tag" className="rounded-lg border border-line px-3 py-2">
            <option value="">Any tag</option>
            {tagList.map((tag) => <option key={tag.key} value={tag.key}>{tag.label} ({tag.contacts})</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">Function (inferred from title)
          <select name="function" className="rounded-lg border border-line px-3 py-2">
            <option value="">Any</option>
            {Object.entries(FUNCTION_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">Level (inferred from title)
          <select name="level" className="rounded-lg border border-line px-3 py-2">
            <option value="">Any</option>
            {Object.entries(LEVEL_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">Sort
          <select name="sort" defaultValue="name" className="rounded-lg border border-line px-3 py-2">
            <option value="name">Name, A to Z</option>
            <option value="recent">Recently added</option>
            <option value="company">Employer</option>
          </select>
        </label>
        <Button type="submit">Search</Button>
        <Button type="reset" variant="ghost">Clear</Button>
      </form>
      <Button variant="outline" aria-expanded={adding} onClick={() => setAdding(!adding)}>{adding ? "Close" : "Add a contact"}</Button>
      {adding && <AddContactForm onCancel={() => setAdding(false)} onSaved={() => { setAdding(false); setPage(1); changed(); }} />}
      <Button variant="ghost" aria-expanded={reviewing} onClick={() => setReviewing(!reviewing)}>{reviewing ? "Close duplicates" : "Possible duplicates"}</Button>
      <Button variant="ghost" aria-expanded={managingTags} onClick={() => setManagingTags(!managingTags)}>{managingTags ? "Close tags" : "Manage tags"}</Button>
      {managingTags && <NetworkTagManager revision={`${revision}:${localRevision}`} onChanged={changed} />}
      {reviewing && <NetworkDuplicates onChanged={() => { setPage(1); changed(); }} />}
      <Button variant="ghost" aria-expanded={manageAliases} onClick={() => setManageAliases(!manageAliases)}>
        Manage private aliases
      </Button>
      {manageAliases && <PrivateAliases onChanged={() => { setPage(1); changed(); }} />}
      <p role="status" className="mt-2 text-sm text-muted">{status}</p>
      {selected.size > 0 && <NetworkBulkTag selected={selected} onDone={changed} onClear={() => setSelected(new Set())} />}
      {result?.error && <Notice className="mt-3" tone="danger">Couldn’t load saved contacts. <Button variant="outline" onClick={retry}>Retry</Button></Notice>}
      {data?.items.length > 0 && (
        <ul className="mt-3 divide-y divide-line">
          {data.items.map((row) => {
            const contact = edits[row.id] ? { ...row, ...edits[row.id] } : row;
            const open = contact.id === expanded;
            const panelId = `network-contact-sources-${contact.id}`;
            return (
              <li key={contact.id} className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="flex h-11 w-11 shrink-0 items-center justify-center">
                    <input type="checkbox" className="h-4 w-4 accent-brand" checked={selected.has(contact.id)} onChange={() => toggle(contact.id)}
                      aria-label={`Select ${contact.name}`} disabled={!selected.has(contact.id) && selected.size >= 100} />
                  </label>
                  <div className="min-w-0 flex-1 break-words">
                    <h3 className="text-sm font-semibold">{contact.name}</h3>
                    {(contact.title || contact.company) && <p className="text-sm text-muted">{[contact.title, contact.company].filter(Boolean).join(" at ")}</p>}
                    {inferredText(contact.inferred) && <p className="text-xs text-muted">{inferredText(contact.inferred)}</p>}
                    {contact.tags?.length > 0 && (
                      <ul aria-label={`Tags for ${contact.name}`} className="mt-1 flex flex-wrap gap-1">
                        {contact.tags.map((tag) => <li key={tag}><Badge>{tag}</Badge></li>)}
                      </ul>
                    )}
                    {contact.matchedNote ? <p className="mt-1 text-xs text-muted">Matched your private note</p>
                      : contact.hasNote && <p className="mt-1 text-xs text-muted">Has a private note</p>}
                    {contact.companyDomain && (
                      <p className="mt-1 text-xs text-muted">
                        Possible employer match. A <a className="underline" href={`/app/jobs?job=${encodeURIComponent(contact.companyDomain.jobId)}`}>job listing</a>
                        {" "}lists {contact.companyDomain.domain} for an employer with this name.
                      </p>
                    )}
                    {contact.companyAlias?.kind === "personal" && (
                      <p className="mt-1 text-xs text-muted">Matched your private alias for {contact.companyAlias.searchedName}.</p>
                    )}
                    {contact.companyAlias?.sourceUrl && (
                      <p className="mt-1 text-xs text-muted">
                        Possible employer match. {contact.companyAlias.shortName} is a published abbreviation of {contact.companyAlias.fullName}.{" "}
                        <a className="underline" href={contact.companyAlias.sourceUrl} target="_blank" rel="noopener noreferrer">Company source</a>
                      </p>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {referral && (
                      <Button aria-label={`${draftFor === contact.id ? "Close the request to" : "Write a request to"} ${contact.name}`}
                        aria-expanded={draftFor === contact.id} onClick={() => setDraftFor(draftFor === contact.id ? null : contact.id)}>
                        {draftFor === contact.id ? "Close request" : "Write a request"}
                      </Button>
                    )}
                    <Button variant="outline" aria-label={`${open ? "Hide details for" : "Notes and sources for"} ${contact.name}`}
                      aria-expanded={open} aria-controls={panelId} onClick={() => setExpanded(open ? null : contact.id)}>
                      {open ? "Hide details" : "Notes and sources"}
                    </Button>
                  </div>
                </div>
                {referral && draftFor === contact.id && <RequestDraft key={`${contact.id}:${referralKey}`} contact={contact} context={referral} />}
                <div id={panelId} hidden={!open} className="mt-3 rounded-lg bg-cream-2 p-3">
                  {open && <ContactNotes personId={contact.id} onChanged={edited} />}
                  {open && <ContactSources personId={contact.id} revision={`${revision}:${localRevision}`} />}
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {data && <Pager data={data} page={page} setPage={setPage} label="Saved contacts pages" />}
    </section>
  );
}
