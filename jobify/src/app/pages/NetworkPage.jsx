import React, { useEffect, useRef, useState } from "react";
import { FileSpreadsheet, Network, ShieldCheck, Upload } from "lucide-react";
import { CONTACT_FIELDS, mapContactPreview, suggestContactMapping } from "../../lib/networkContactMapping.js";
import { computeFileSha256, extractMappedBatches } from "../../lib/networkImportPreview.js";
import { networkService } from "../../services/networkService.js";
import { useApp } from "../AppProvider.jsx";
import { Badge, Button, Field, Notice, PageHeader, Select } from "../ui.jsx";

const READ_TIMEOUT_MS = 30_000;
const DELIMITER_NAMES = { ",": "Comma", ";": "Semicolon", "\t": "Tab", "|": "Pipe" };
const READ_ERROR = "The file could not be read in this browser. Try an extracted CSV.";
const DETAIL_FIELDS = CONTACT_FIELDS.filter(({ key }) => !["name", "firstName", "lastName"].includes(key));

function MappingPreview({ preview, file }) {
  const [mapping, setMapping] = useState(() => suggestContactMapping(preview.columns, preview.mapProfileUrl));
  const [uploadState, setUploadState] = useState(null);
  const contacts = preview.sample.map((row) => mapContactPreview(row, mapping));
  const withName = contacts.filter((contact) => contact.name).length;
  const nameMapped = ["name", "firstName", "lastName"].some((field) => mapping[field] >= 0);

  const startUpload = async () => {
    if (!nameMapped || !file) return;
    setUploadState({ status: "uploading", uploadedRows: 0, totalRows: preview.rowCount, currentBatch: 0, totalBatches: 1 });
    try {
      const state = await networkService.getImportState();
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
        generation: state.generation,
      };

      let session;
      try {
        session = await networkService.createImport(manifest);
      } catch (err) {
        if (err.status === 409) {
          setUploadState({
            status: "error",
            error: "An import session is already active for a different file or mapping.",
            canCancelExisting: Boolean(state.activeSessionId),
            existingSessionId: state.activeSessionId,
          });
          return;
        }
        throw err;
      }

      const { batches } = await extractMappedBatches(file, mapping, preview.delimiter);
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
        const progress = await networkService.uploadBatch(session.id, i, batches[i]);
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
        status: "staged",
        sessionId: session.id,
        uploadedRows: preview.rowCount,
        totalRows: preview.rowCount,
        currentBatch: totalBatches,
        totalBatches,
      });
    } catch (err) {
      setUploadState({
        status: "error",
        error: err.message || "Failed to stage contacts. Try again.",
      });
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
        <div className="mt-4 grid gap-x-4 gap-y-3 sm:grid-cols-2">
          {CONTACT_FIELDS.map(({ key, label }) => (
            <Field key={key} label={label} htmlFor={`network-column-${key}`} className="min-w-0">
              <Select id={`network-column-${key}`} className="w-full min-w-0 max-md:min-h-11"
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
        <div className="mt-5 border-t border-line pt-4">
          <div className="flex flex-wrap items-center gap-3">
            <Button disabled={!nameMapped || uploadState?.status === "uploading"} onClick={startUpload}>
              <Upload aria-hidden="true" className="size-4" />
              {uploadState?.status === "uploading"
                ? `Staging batches (${uploadState.currentBatch}/${uploadState.totalBatches})…`
                : uploadState?.status === "staged"
                ? "Contacts staged"
                : "Stage contacts for review"}
            </Button>
            {uploadState?.sessionId && (
              <Button variant="ghost" onClick={cancelUpload} disabled={uploadState?.status === "uploading"}>
                Cancel staged import
              </Button>
            )}
          </div>
          {uploadState?.status === "uploading" && (
            <Notice className="mt-3 rounded-lg" tone="neutral">
              Staging batch {uploadState.currentBatch} of {uploadState.totalBatches} ({uploadState.uploadedRows.toLocaleString()} of {uploadState.totalRows.toLocaleString()} contacts uploaded)…
            </Notice>
          )}
          {uploadState?.status === "staged" && (
            <Notice className="mt-3 rounded-lg" tone="success">
              All {uploadState.totalRows.toLocaleString()} contacts successfully staged for review (Session: {uploadState.sessionId.slice(0, 8)}…).
            </Notice>
          )}
          {uploadState?.status === "error" && (
            <Notice className="mt-3 rounded-lg" tone="danger">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span>{uploadState.error}</span>
                {uploadState.canCancelExisting && (
                  <Button variant="secondary" onClick={cancelExistingAndRetry}>
                    Cancel previous session & retry
                  </Button>
                )}
              </div>
            </Notice>
          )}
        </div>
      </section>

      <section aria-labelledby="network-preview-title" className="min-w-0 overflow-hidden rounded-xl border border-line bg-white">
        <div className="border-b border-line px-4 py-4 md:px-5">
          <h2 id="network-preview-title" className="font-display text-[19px]">Contact preview</h2>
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

function LocalImportPreview() {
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
      setRead(null);
      setDelimiter("");
      setFile(selected);
    }
    event.target.value = "";
  };

  return (
    <div className="mx-auto grid max-w-7xl gap-4 px-4 pb-24 pt-5 md:px-6">
      <section aria-labelledby="network-file-title" className="rounded-xl border border-line bg-white p-4 md:p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-0">
            <h2 id="network-file-title" className="font-display text-[20px]">Preview contacts</h2>
            <p className="mt-1 text-sm text-muted">Choose a CSV or a LinkedIn ZIP that contains Connections.csv.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input ref={input} className="sr-only" tabIndex={-1} type="file" accept=".csv,.zip"
              aria-label="Contact file" onChange={choose} />
            <Button ref={picker} onClick={() => input.current?.click()}>
              <FileSpreadsheet aria-hidden="true" className="size-4" />{file ? "Choose another file" : "Choose contacts file"}
            </Button>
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
      </section>
      {busy && <Notice className="rounded-lg">Reading the contact file…</Notice>}
      {result?.error && <Notice className="rounded-lg" tone="danger">{result.error}</Notice>}
      {result?.preview && <MappingPreview preview={result.preview} file={file} />}
    </div>
  );
}

export default function NetworkPage() {
  const { user } = useApp();
  return (
    <>
      <PageHeader icon={Network} title="Network" />
      <LocalImportPreview key={user?.id} />
    </>
  );
}
