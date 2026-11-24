import React, { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Check, FileSpreadsheet, Network, ShieldCheck, Upload } from "lucide-react";
import { CONTACT_FIELDS, lacksEmployers, mapContactPreview, suggestContactMapping } from "../../lib/networkContactMapping.js";
import { computeFileSha256, extractMappedBatches } from "../../lib/networkImportPreview.js";
import { networkService } from "../../services/networkService.js";
import { isLive } from "../../lib/apiClient.js";
import { useApp } from "../AppProvider.jsx";
import NetworkContacts from "./NetworkContacts.jsx";
import NetworkData from "./NetworkData.jsx";
import NetworkPastEmployers from "./NetworkPastEmployers.jsx";
import NetworkAlerts from "./NetworkAlerts.jsx";
import NetworkProgress from "./NetworkProgress.jsx";
import NetworkGettingStarted from "./NetworkGettingStarted.jsx";
import { ReferralBanner, useReferralContext } from "./NetworkReferral.jsx";
import { contextFromSearch } from "../../lib/networkReferral.js";
import { Badge, Button, Field, Notice, PageHeader, Select } from "../ui.jsx";

const READ_TIMEOUT_MS = 30_000;
const FICTIONAL_ROWS = [
  ["Mira Fern", "Cobalt Orchard", "Product designer"],
  ["Ravi Vale", "Paper Kite Studio", "Engineer"],
  ["Nora Wren", "Cobalt Orchard", "Research lead"],
];
const FICTIONAL_PREVIEW = {
  columns: ["Name", "Company", "Job title"],
  sample: FICTIONAL_ROWS,
  rowCount: FICTIONAL_ROWS.length,
};
const DELIMITER_NAMES = { ",": "Comma", ";": "Semicolon", "\t": "Tab", "|": "Pipe" };
const READ_ERROR = "The file could not be read in this browser. Try an extracted CSV.";
const DETAIL_FIELDS = CONTACT_FIELDS.filter(({ key }) => !["name", "firstName", "lastName"].includes(key));
const REPORT_REASONS = new Map([
  ["duplicate_in_file", "Duplicate profile in file"],
  ["identity_conflict", "Profile matches multiple saved contacts"],
  ["missing_name", "Missing name"],
  ["field_too_long", "Field exceeds the allowed length"],
]);

function downloadImportReport(issues) {
  const lines = ["Contact row,Reason"];
  for (const { row, reason } of issues) {
    if (Number.isSafeInteger(row) && row > 0 && REPORT_REASONS.has(reason)) {
      lines.push(`${row},${REPORT_REASONS.get(reason)}`);
    }
  }
  const url = URL.createObjectURL(new Blob([lines.join("\r\n")], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "network-import-report.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function MappingPreview({ preview, file, onClear, onImported }) {
  const [mapping, setMapping] = useState(() => suggestContactMapping(preview.columns, preview.mapProfileUrl, preview.profileColumn));
  const [uploadState, setUploadState] = useState(null);
  const upload = useRef(null);
  useEffect(() => () => upload.current?.abort(), []);
  const contacts = preview.sample.map((row) => mapContactPreview(row, mapping));
  const withName = contacts.filter((contact) => contact.name).length;
  const nameMapped = ["name", "firstName", "lastName"].some((field) => mapping[field] >= 0);
  const canUpload = Boolean(file) && isLive();
  const mappingLocked = Boolean(uploadState && uploadState.status !== "error");

  const startUpload = async () => {
    if (!canUpload || !nameMapped || !file) return;
    if (upload.current) return;
    const operation = new AbortController();
    upload.current = operation;
    const { signal } = operation;
    setUploadState({ status: "uploading", uploadedRows: 0, totalRows: preview.rowCount, currentBatch: 0, totalBatches: 1 });
    try {
      const fileSha256 = await computeFileSha256(file);
      const activeMapping = Object.fromEntries(
        Object.entries(mapping).filter(([, idx]) => Number(idx) >= 0)
      );
      const manifest = {
        provider: preview.format,
        file_sha256: fileSha256,
        delimiter: preview.delimiter,
        mapping: activeMapping,
        row_count: preview.rowCount,
      };
      const { batches } = await extractMappedBatches(file, mapping, preview.delimiter);
      signal.throwIfAborted();
      const state = await networkService.getImportState();
      signal.throwIfAborted();

      let session;
      if (state.activeSessionId) {
        const active = await networkService.inspectImport(state.activeSessionId);
        const { mapping: savedMapping, ...savedFile } = active.manifest;
        const { mapping: selectedMapping, ...selectedFile } = manifest;
        const matches = Object.entries(selectedFile).every(([key, value]) => savedFile[key] === value)
          && Object.keys(savedMapping).length === Object.keys(selectedMapping).length
          && Object.entries(selectedMapping).every(([key, value]) => savedMapping[key] === value);
        if (!matches) {
          setUploadState({
            status: "error",
            error: "An import session is already active for a different file or mapping.",
            canCancelExisting: Boolean(state.activeSessionId),
            existingSessionId: state.activeSessionId,
          });
          return;
        }
        session = active;
      } else {
        session = await networkService.createImport({ ...manifest, generation: state.generation });
      }

      const totalBatches = batches.length;
      const received = new Set(session.receivedBatchIndexes || []);
      let uploadedRows = session.receivedRows || 0;

      setUploadState({
        status: "uploading",
        sessionId: session.id,
        uploadedRows,
        totalRows: preview.rowCount,
        currentBatch: received.size,
        totalBatches,
      });

      for (let i = 0; i < totalBatches; i++) {
        if (received.has(i)) continue;
        signal.throwIfAborted();
        const progress = await networkService.uploadBatch(session.id, i, batches[i], signal);
        uploadedRows = progress.receivedRows;
        setUploadState({
          status: "uploading",
          sessionId: session.id,
          uploadedRows,
          totalRows: preview.rowCount,
          currentBatch: i + 1,
          totalBatches,
        });
      }

      setUploadState({
        status: "reviewing",
        sessionId: session.id,
        uploadedRows: preview.rowCount,
        totalRows: preview.rowCount,
        currentBatch: totalBatches,
        totalBatches,
      });

      signal.throwIfAborted();
      const serverPreview = await networkService.previewImport(session.id);
      setUploadState({
        status: "staged",
        sessionId: session.id,
        uploadedRows: preview.rowCount,
        totalRows: preview.rowCount,
        currentBatch: totalBatches,
        totalBatches,
        serverPreview,
      });
    } catch (err) {
      if (signal.aborted) return;
      setUploadState((previous) => ({
        status: "error",
        sessionId: previous?.sessionId,
        error: err.message || "Failed to stage contacts. Try again.",
      }));
    } finally {
      upload.current = null;
    }
  };

  const commitImport = async () => {
    if (!uploadState?.sessionId || !uploadState?.serverPreview) return;
    const { sessionId, serverPreview } = uploadState;
    setUploadState((prev) => ({ ...prev, status: "committing" }));
    try {
      const result = await networkService.commitImport(sessionId, serverPreview.previewVersion);
      onImported();
      setUploadState({
        status: "committed",
        result,
      });
    } catch (err) {
      setUploadState((prev) => ({
        ...prev,
        status: "commitFailed",
        error: err.message || "Failed to commit contacts import. Try again.",
      }));
    }
  };

  const cancelUpload = async () => {
    if (!uploadState?.sessionId) return;
    try {
      await networkService.cancelImport(uploadState.sessionId);
      setUploadState(null);
    } catch (err) {
      setUploadState((prev) => ({ ...prev, error: err.message || "Failed to cancel import" }));
    }
  };

  const cancelExistingAndRetry = async () => {
    if (!uploadState?.existingSessionId) return;
    try {
      await networkService.cancelImport(uploadState.existingSessionId);
      setUploadState(null);
      startUpload();
    } catch (err) {
      setUploadState((prev) => ({ ...prev, error: err.message || "Failed to cancel existing session" }));
    }
  };

  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <section aria-labelledby="network-mapping-title" className="min-w-0 rounded-xl border border-line bg-white p-4 md:p-5">
        <h2 id="network-mapping-title" className="font-display text-[19px]">Map columns</h2>
        <p className="mt-1 text-sm text-muted">Choose a full name column or map the first and last names. Other fields are optional.</p>
        {lacksEmployers(preview, mapping) && (
          <Notice tone="warning" className="mt-3 rounded-lg text-left">
            This LinkedIn file has no employers or job titles: LinkedIn stopped including them in its export in December 2026.
            Your contacts will be saved with their names and profile links, so they won’t count as people you know at a
            company yet. To add employers, edit a contact, or also import your Google or Outlook contacts: Possible
            duplicates then offers to combine the same person and keeps the employer.
          </Notice>
        )}
        <div className="mt-4 grid gap-x-4 gap-y-3 sm:grid-cols-2">
          {CONTACT_FIELDS.map(({ key, label }) => (
            <Field key={key} label={label} htmlFor={`network-column-${key}`} className="min-w-0">
              <Select id={`network-column-${key}`} className="w-full min-w-0 max-md:min-h-11" disabled={mappingLocked}
                value={mapping[key]} onChange={(event) => setMapping({ ...mapping, [key]: Number(event.target.value) })}>
                <option value={-1}>Not mapped</option>
                {preview.columns.map((column, index) => (
                  <option key={index} value={index}
                    disabled={CONTACT_FIELDS.some((field) => field.key !== key && mapping[field.key] === index)}>
                    {column || `Column ${index + 1}`}
                  </option>
                ))}
              </Select>
            </Field>
          ))}
        </div>
        {canUpload && <div className="mt-5 border-t border-line pt-4">
          <div className="flex flex-wrap items-center gap-3">
            <Button
              disabled={!nameMapped || ["uploading", "reviewing", "staged", "committing", "commitFailed", "committed"].includes(uploadState?.status)}
              onClick={startUpload}
            >
              <Upload aria-hidden="true" className="size-4" />
              {uploadState?.status === "uploading"
                ? `Staging batches (${uploadState.currentBatch}/${uploadState.totalBatches})…`
                : uploadState?.status === "reviewing"
                ? "Validating import…"
                : uploadState?.status === "committing"
                ? "Importing contacts…"
                : uploadState?.status === "committed"
                ? "Contacts imported"
                : uploadState?.status === "staged"
                ? "Contacts staged"
                : "Stage contacts for review"}
            </Button>
            {uploadState?.sessionId && uploadState?.status !== "committed" && (
              <Button
                variant="ghost"
                onClick={cancelUpload}
                disabled={["uploading", "reviewing", "committing"].includes(uploadState?.status)}
              >
                Cancel staged import
              </Button>
            )}
          </div>
          {uploadState?.status === "uploading" && (
            <Notice className="mt-3 rounded-lg" tone="neutral">
              Staging batch {uploadState.currentBatch} of {uploadState.totalBatches} ({uploadState.uploadedRows.toLocaleString()} of {uploadState.totalRows.toLocaleString()} contacts uploaded)…
            </Notice>
          )}
          {uploadState?.status === "reviewing" && (
            <Notice className="mt-3 rounded-lg" tone="neutral">
              Validating staged contacts and generating server preview…
            </Notice>
          )}
          {uploadState?.status === "staged" && uploadState?.serverPreview && (
            <div className="mt-4 rounded-xl border border-line bg-cream-2 p-4">
              <h3 className="font-display text-[16px]">Import review</h3>
              <p className="mt-1 text-xs text-muted">
                Reviewed {uploadState.serverPreview.totalRows.toLocaleString()} contact rows.
              </p>
              <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                <div className="rounded-lg border border-line bg-white p-2.5">
                  <div className="text-[11px] text-muted">New contacts</div>
                  <div className="font-display text-lg font-semibold text-ink">
                    {uploadState.serverPreview.newContacts.toLocaleString()}
                  </div>
                </div>
                <div className="rounded-lg border border-line bg-white p-2.5">
                  <div className="text-[11px] text-muted">Existing matches</div>
                  <div className="font-display text-lg font-semibold text-ink">
                    {uploadState.serverPreview.existingMatches.toLocaleString()}
                  </div>
                </div>
                <div className="rounded-lg border border-line bg-white p-2.5">
                  <div className="text-[11px] text-muted">In-file duplicates</div>
                  <div className="font-display text-lg font-semibold text-ink">
                    {uploadState.serverPreview.duplicatesInFile.toLocaleString()}
                  </div>
                </div>
                <div className="rounded-lg border border-line bg-white p-2.5">
                  <div className="text-[11px] text-muted">Invalid rows</div>
                  <div className="font-display text-lg font-semibold text-ink">
                    {uploadState.serverPreview.invalidRows.toLocaleString()}
                  </div>
                </div>
              </div>
              {uploadState.serverPreview.conflictingRows > 0 && (
                <p className="mt-3 text-sm text-muted">
                  {uploadState.serverPreview.conflictingRows.toLocaleString()} rows match multiple saved contacts and will be skipped.
                </p>
              )}
              {uploadState.serverPreview.overLimit && (
                <Notice className="mt-3 rounded-lg" tone="warning">
                  This would take you past {uploadState.serverPreview.contactLimit.toLocaleString()} saved contacts (you have{" "}
                  {uploadState.serverPreview.savedContacts.toLocaleString()}). Delete an older import under “Your imported data”, or import a smaller file.
                </Notice>
              )}
              <div className="mt-4 flex flex-wrap items-center gap-3">
                <Button onClick={commitImport} disabled={uploadState.serverPreview.overLimit}>
                  <Check aria-hidden="true" className="size-4" />
                  Confirm import
                </Button>
                <Button variant="ghost" onClick={cancelUpload}>
                  Cancel staged import
                </Button>
              </div>
            </div>
          )}
          {uploadState?.status === "committing" && (
            <Notice className="mt-3 rounded-lg" tone="neutral">
              Committing contacts atomically to your private network…
            </Notice>
          )}
          {uploadState?.status === "committed" && (
            <div className="mt-4 rounded-xl border border-line bg-cream-2 p-4">
              <Notice className="mb-3 rounded-lg" tone="success">
                Import complete. {uploadState.result.created.toLocaleString()} created, {uploadState.result.matched.toLocaleString()} matched,
                {" "}{uploadState.result.skipped.toLocaleString()} skipped, {uploadState.result.invalid.toLocaleString()} invalid.
              </Notice>
              {uploadState.result.importedAt && (
                <p className="mb-3 text-sm text-muted">
                  Imported <time dateTime={uploadState.result.importedAt}>{new Date(uploadState.result.importedAt).toLocaleString()}</time>
                </p>
              )}
              {uploadState.result.issues?.length > 0 && (
                <>
                  <p className="mb-3 text-sm text-muted">Report row numbers start at the first contact after the header.</p>
                  <Button className="mr-2" variant="outline" onClick={() => downloadImportReport(uploadState.result.issues)}>
                    Download import report
                  </Button>
                </>
              )}
              <Button variant="outline" onClick={() => { setUploadState(null); onClear?.(); }}>
                Import another file
              </Button>
            </div>
          )}
          {["error", "commitFailed"].includes(uploadState?.status) && (
            <Notice className="mt-3 rounded-lg" tone="danger">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span>{uploadState.error}</span>
                {uploadState.status === "commitFailed" && <Button onClick={commitImport}>Retry confirmation</Button>}
                {uploadState.canCancelExisting && (
                  <Button variant="secondary" onClick={cancelExistingAndRetry}>
                    Cancel previous session & retry
                  </Button>
                )}
              </div>
            </Notice>
          )}
        </div>}
      </section>

      <section aria-labelledby="network-preview-title" className="min-w-0 overflow-hidden rounded-xl border border-line bg-white">
        <div className="border-b border-line px-4 py-4 md:px-5">
          <h2 id="network-preview-title" className="font-display text-[19px]">{file ? "Contact preview" : "Fictional contact preview"}</h2>
          <p className="mt-1 text-sm text-muted" role="status">
            {contacts.length} sample rows from {preview.rowCount.toLocaleString()} total.
            {" "}{nameMapped ? `${withName} of ${contacts.length} sample rows have a name.` : "Map a name column to identify the contacts."}
          </p>
        </div>
        <ul className="divide-y divide-line" aria-label="Sample contacts">
          {contacts.map((contact, index) => {
            const details = DETAIL_FIELDS.filter(({ key }) => contact[key]);
            return (
              <li className="px-4 py-3 md:px-5" key={index}>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="min-w-0 break-words text-sm font-semibold">{contact.name || `Row ${index + 1}`}</h3>
                  {!contact.name && <Badge tone="warning">Missing name</Badge>}
                </div>
                {details.length > 0 && (
                  <dl className="mt-2 grid gap-2 text-xs sm:grid-cols-2">
                    {details.map(({ key, label }) => (
                      <div key={key} className="min-w-0">
                        <dt className="text-muted">{label}</dt>
                        <dd className="break-words">{contact[key]}</dd>
                      </div>
                    ))}
                  </dl>
                )}
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}

function LinkedInExportGuide({ userId }) {
  const storageKey = userId ? `network.linkedinExportRequested.${userId}` : null;
  const [requested, setRequested] = useState(() => {
    try {
      return Boolean(storageKey && localStorage.getItem(storageKey) === "1");
    } catch {
      return false;
    }
  });
  const [storageError, setStorageError] = useState(false);

  useEffect(() => {
    if (!storageKey) return;

    function syncReminder(event) {
      try {
        const storage = window.localStorage;
        if (event && (event.storageArea !== storage || (event.key !== null && event.key !== storageKey))) return;
        setRequested(storage.getItem(storageKey) === "1");
        setStorageError(false);
      } catch {
        // Keep the last known state if browser storage becomes unavailable.
      }
    }

    window.addEventListener("storage", syncReminder);
    syncReminder();
    return () => window.removeEventListener("storage", syncReminder);
  }, [storageKey]);

  function updateReminder(checked) {
    try {
      if (checked) localStorage.setItem(storageKey, "1");
      else localStorage.removeItem(storageKey);
      setRequested(checked);
      setStorageError(false);
    } catch {
      setStorageError(true);
    }
  }

  return (
    <details className="mt-4 border-t border-line pt-3 text-sm">
      <summary className="cursor-pointer py-1 font-medium">
        {requested ? "LinkedIn export requested · view next steps" : "How to get your LinkedIn connections"}
      </summary>
      <ol className="my-3 list-decimal space-y-2 pl-5">
        <li>On a computer, open LinkedIn’s Me menu and choose Settings &amp; Privacy.</li>
        <li>Under Data privacy, open Get a copy of your data. Choose the larger archive that includes connections, then request it.</li>
        <li>When LinkedIn emails your download link, save the ZIP. Return here and choose the ZIP or its Connections.csv file to preview your contacts.</li>
      </ol>
      <p className="mb-3 text-muted">Since December 2026 LinkedIn’s export has names, profile links and connection dates, but no employers, job
        titles or emails. Google and Outlook contact exports usually include employers, so importing one of those as well helps
        Jingalala show who you know at a company.</p>
      <a className="underline" href="https://www.linkedin.com/help/linkedin/answer/a566336" target="_blank" rel="noopener noreferrer">LinkedIn’s export guide</a>
      {storageKey && (
        <label className="mt-3 flex min-h-11 items-center gap-2">
          <input type="checkbox" checked={requested} onChange={(event) => updateReminder(event.target.checked)} />
          I requested my export (remember in this browser)
        </label>
      )}
      {storageError && <p role="alert">Your browser couldn’t save this change. You can still preview your file when it arrives.</p>}
    </details>
  );
}

function LocalImportPreview({ userId, referral, onClearReferral }) {
  const [showSample, setShowSample] = useState(false);
  const [directoryRevision, setDirectoryRevision] = useState(0);
  const [contactRevision, setContactRevision] = useState(0);
  const panelRevision = directoryRevision + contactRevision;
  const input = useRef(null);
  const picker = useRef(null);
  const [delimiter, setDelimiter] = useState("");
  const [file, setFile] = useState(null);
  const [read, setRead] = useState(null);
  const result = read?.file === file && read?.delimiter === delimiter ? read : null;
  const busy = Boolean(file && !result);

  useEffect(() => {
    if (!file) return;
    let worker;
    try {
      worker = new Worker(new URL("../../lib/networkImportPreview.worker.js", import.meta.url), { type: "module" });
    } catch {
      setRead({ file, delimiter, error: READ_ERROR });
      return;
    }
    let active = true;
    const finish = (data) => {
      if (!active) return;
      active = false;
      clearTimeout(timer);
      worker.terminate();
      setRead({ file, delimiter, ...data });
    };
    const timer = setTimeout(() => finish({ error: "Reading took too long. Try a smaller CSV." }), READ_TIMEOUT_MS);
    worker.onmessage = ({ data }) => finish(data);
    worker.onerror = () => finish({ error: READ_ERROR });
    worker.onmessageerror = () => finish({ error: READ_ERROR });
    try {
      worker.postMessage({ file, delimiter });
    } catch {
      finish({ error: READ_ERROR });
    }
    return () => {
      active = false;
      clearTimeout(timer);
      worker.terminate();
    };
  }, [file, delimiter]);

  const choose = (event) => {
    const selected = event.target.files?.[0];
    if (selected) {
      setShowSample(false);
      setRead(null);
      setDelimiter("");
      setFile(selected);
    }
    event.target.value = "";
  };

  return (
    <div className="mx-auto grid max-w-7xl gap-4 px-4 pb-24 pt-5 md:px-6">
      <ReferralBanner referral={referral} onClear={onClearReferral} />
      {isLive() && <NetworkGettingStarted revision={panelRevision} />}
      <section aria-labelledby="network-file-title" className="rounded-xl border border-line bg-white p-4 md:p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-0">
            <h2 id="network-file-title" className="font-display text-[20px]">Preview contacts</h2>
            <p className="mt-1 text-sm text-muted">Choose a CSV (including a Google Contacts or Outlook export), a vCard (.vcf) file, or a LinkedIn ZIP that contains Connections.csv.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input ref={input} className="sr-only" tabIndex={-1} type="file" accept=".csv,.zip,.vcf"
              aria-label="Contact file" onChange={choose} />
            <Button ref={picker} onClick={() => input.current?.click()}>
              <FileSpreadsheet aria-hidden="true" className="size-4" />{file ? "Choose another file" : "Choose contacts file"}
            </Button>
            {!file && (
              <Button variant="outline" aria-expanded={showSample} onClick={() => setShowSample(!showSample)}>
                {showSample ? "Close fictional preview" : "Try fictional contacts"}
              </Button>
            )}
            {file && (
              <Button variant="ghost" onClick={() => { setFile(null); setRead(null); picker.current?.focus(); }}>
                {busy ? "Cancel preview" : "Clear preview"}
              </Button>
            )}
          </div>
        </div>
        <p className="mt-4 flex items-center gap-2 text-xs text-muted">
          <ShieldCheck aria-hidden="true" className="size-4 shrink-0 text-brand" />
          Your file and sample contacts stay on this device. This preview saves no contacts.
        </p>
        {file && <p className="mt-3 break-all text-xs font-medium text-ink-2">{file.name}</p>}
        {file && (
          <Field label="Column delimiter" htmlFor="network-delimiter" className="mt-3">
            <Select id="network-delimiter" value={delimiter} onChange={(event) => setDelimiter(event.target.value)}>
              <option value="">Auto-detect{!delimiter && result?.preview ? ` (${DELIMITER_NAMES[result.preview.delimiter]})` : ""}</option>
              {Object.entries(DELIMITER_NAMES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </Select>
          </Field>
        )}
        <LinkedInExportGuide userId={userId} />
      </section>
      {busy && <Notice className="rounded-lg">Reading the contact file…</Notice>}
      {result?.error && <Notice className="rounded-lg" tone="danger">{result.error}</Notice>}
      {showSample && !file && <MappingPreview preview={FICTIONAL_PREVIEW} />}
      {result?.preview && (
        <MappingPreview
          preview={result.preview}
          file={file}
          onImported={() => setDirectoryRevision((value) => value + 1)}
          onClear={() => { setFile(null); setRead(null); picker.current?.focus(); }}
        />
      )}
      {isLive() && <NetworkContacts revision={directoryRevision} onChanged={() => setContactRevision((value) => value + 1)}
        referral={referral.status === "ready" ? referral.context : null} />}
      {isLive() && <NetworkProgress revision={panelRevision} />}
      {isLive() && <NetworkAlerts revision={panelRevision} />}
      {isLive() && <NetworkPastEmployers revision={panelRevision} />}
      <NetworkData live={isLive()} revision={panelRevision} onChanged={() => setDirectoryRevision((value) => value + 1)} />
    </div>
  );
}

export default function NetworkPage() {
  const { user } = useApp();
  const [params, setParams] = useSearchParams();
  const referral = useReferralContext(contextFromSearch(params));
  const clearReferral = () => setParams((current) => {
    const next = new URLSearchParams(current);
    next.delete("job");
    next.delete("application");
    return next;
  }, { replace: true });
  return (
    <>
      <PageHeader icon={Network} title="Network" />
      <LocalImportPreview key={user?.id} userId={user?.id} referral={referral} onClearReferral={clearReferral} />
    </>
  );
}
