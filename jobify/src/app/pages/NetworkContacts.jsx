import React, { useEffect, useState } from "react";
import { networkService } from "../../services/networkService.js";
import { Badge, Button, Notice } from "../ui.jsx";

const PAGE_SIZE = 10;
const SOURCE_LABELS = new Map([["csv", "CSV import"], ["linkedin", "LinkedIn export"]]);
const SOURCE_DATE = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeZone: "UTC" });
const IMPORT_DATE = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

function useContactPage(page, revision, personId = null, search = "", company = "") {
  const [state, setState] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const key = JSON.stringify([page, revision, personId, attempt, search, company]);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    const query = { page, pageSize: PAGE_SIZE };
    const request = personId === null
      ? networkService.listContacts(query, signal, search, company)
      : networkService.getContact(personId, query, signal);
    request.then((data) => {
      if (!signal.aborted) setState({ key, data });
    }).catch(() => {
      if (!signal.aborted) setState({ key, error: true });
    });
    return () => controller.abort();
  }, [key, page, personId, search, company]);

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

export default function NetworkContacts({ revision }) {
  const [page, setPage] = useState(1);
  const [expanded, setExpanded] = useState(null);
  const [filters, setFilters] = useState({ search: "", company: "" });
  const { result, retry } = useContactPage(page, revision, null, filters.search, filters.company);
  function apply(search, company) {
    setFilters({ search: search.trim(), company: company.trim() });
    setPage(1);
    setExpanded(null);
  }
  const data = result?.data;
  let status = "";
  if (!result) {
    status = "Loading saved contacts…";
  } else if (data?.total === 0) {
    status = filters.search || filters.company
      ? "No saved contacts match these filters." : "Imported contacts will appear here.";
  } else if (data) {
    status = data.total.toLocaleString() + (data.total === 1 ? " contact found." : " contacts found.");
  }

  return (
    <section aria-labelledby="network-contacts-title" className="rounded-xl border border-line bg-white p-4 md:p-5">
      <h2 id="network-contacts-title" className="font-display text-[20px]">Saved contacts</h2>
      <form role="search" aria-label="Search saved contacts" className="mt-3 flex flex-wrap items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          const values = new FormData(event.currentTarget);
          apply(values.get("search"), values.get("company"));
        }}
        onReset={() => apply("", "")}>
        <label className="grid gap-1 text-sm">Name, company or title
          <input name="search" type="search" maxLength={120} className="rounded-lg border border-line px-3 py-2" />
        </label>
        <label className="grid gap-1 text-sm">Exact company name
          <input name="company" maxLength={255} className="rounded-lg border border-line px-3 py-2" />
        </label>
        <Button type="submit">Search</Button>
        <Button type="reset" variant="ghost">Clear</Button>
      </form>
      <p role="status" className="mt-2 text-sm text-muted">{status}</p>
      {result?.error && <Notice className="mt-3" tone="danger">Couldn’t load saved contacts. <Button variant="outline" onClick={retry}>Retry</Button></Notice>}
      {data?.items.length > 0 && (
        <ul className="mt-3 divide-y divide-line">
          {data.items.map((contact) => {
            const open = contact.id === expanded;
            const panelId = `network-contact-sources-${contact.id}`;
            return (
              <li key={contact.id} className="py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="min-w-0 break-words">
                    <h3 className="text-sm font-semibold">{contact.name}</h3>
                    {(contact.title || contact.company) && <p className="text-sm text-muted">{[contact.title, contact.company].filter(Boolean).join(" at ")}</p>}
                  </div>
                  <Button variant="outline" aria-label={`${open ? "Hide" : "View"} sources for ${contact.name}`}
                    aria-expanded={open} aria-controls={panelId} onClick={() => setExpanded(open ? null : contact.id)}>
                    {open ? "Hide sources" : "View sources"}
                  </Button>
                </div>
                <div id={panelId} hidden={!open} className="mt-3 rounded-lg bg-cream-2 p-3">
                  {open && <ContactSources personId={contact.id} revision={revision} />}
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
