import Papa from "papaparse";
import { BlobReader, ZipReader } from "@zip.js/zip.js/index-native.js";
import { normalizeHeader } from "./networkContactMapping.js";
import { VcardError, parseVcards } from "./networkVcard.js";

const MIB = 1024 * 1024;
export const PREVIEW_LIMITS = { zipMiB: 64, csvMiB: 16, rows: 30_000 };
const MAX_ENTRIES = 1024;
const MAX_COLUMNS = 64;
const MAX_HEADER_LENGTH = 160;
const MAX_CELL_LENGTH = 4096;
const SAMPLE_SIZE = 8;
// The columns every LinkedIn Connections.csv has. Since December 2026 the export no longer has Email Address, Company or
// Position, so those can't be required (a file without them was read as a generic CSV and labelled "CSV import").
const LINKEDIN_EXPORT_HEADERS = ["first name", "last name", "connected on"];
// Contact exports recognised by their own headings (synthetic copies of each layout are in the tests).
const GOOGLE_NAME = [["first name", "given name"], ["organization name", "organization 1 - name"], ["e-mail 1 - value"]];
const OUTLOOK_NAME = [["first name"], ["e-mail address"], ["job title"], ["middle name"]];
const WEBSITE_COLUMN = /^(url|web page|personal web page|business web page|website \d+ - value|website)$/;

function exportFormat(headers) {
  const has = (options) => options.some((option) => headers.includes(option));
  if (GOOGLE_NAME.every(has)) return "google";
  if (OUTLOOK_NAME.every(has) && headers.includes("company")) return "outlook";
  return null;
}

class PreviewError extends Error {}

function linkedInHeaderStart(text, delimiter) {
  let offset = 0;
  for (const line of text.slice(0, 16_384).split("\n", 25)) {
    const parsed = Papa.parse(line, { delimiter });
    const names = parsed.data[0]?.map(normalizeHeader);
    if (!parsed.errors.length && names?.includes("first name") && names.includes("last name")) return offset;
    offset += line.length + 1;
  }
  throw new PreviewError("The LinkedIn connections header is missing. Choose Connections.csv from your export.");
}

function isLinkedInProfile(value) {
  try {
    const url = new URL(value);
    return ["https:", "http:"].includes(url.protocol)
      && /^(?:[a-z0-9-]+\.)*linkedin\.com$/i.test(url.hostname)
      && /^\/in\/[^/]+\/?$/.test(url.pathname);
  } catch {
    return false;
  }
}

function csvLayout(text, fromZip, delimiter) {
  const hasNotes = /^\s*notes:[ \t]*(?:\r?\n|$)/i.test(text);
  const findHeader = fromZip || hasNotes;
  const separator = delimiter || (findHeader ? "," : "");
  const start = findHeader ? linkedInHeaderStart(text, separator) : 0;
  return { separator, start, hasNotes };
}

function parseCsv(text, fromZip, delimiter, fileName) {
  const { separator, start, hasNotes } = csvLayout(text, fromZip, delimiter);
  let columns;
  let urlColumn = -1;
  let websiteColumns = [];
  const websiteEvidence = new Map();
  let hasProfile = false;
  let hasOtherUrl = false;
  let detectedDelimiter;
  let rowCount = 0;
  let failure;
  const sample = [];

  Papa.parse(text.slice(start), {
    delimiter: separator,
    delimitersToGuess: [",", "\t", ";", "|"],
    skipEmptyLines: "greedy",
    step({ data: row, errors, meta }, parser) {
      if (errors.some(({ code }) => code !== "UndetectableDelimiter")) {
        failure = "This CSV contains a malformed row. Re-export the file and try again.";
      } else if (!columns) {
        if (row.length > MAX_COLUMNS || row.some((label) => label.length > MAX_HEADER_LENGTH)) {
          failure = "There are too many columns or a column heading is too long.";
        } else {
          columns = row.map((label) => label.trim());
          detectedDelimiter = meta.delimiter;
          urlColumn = columns.map(normalizeHeader).indexOf("url");
          websiteColumns = columns.map(normalizeHeader).flatMap((name, index) => (WEBSITE_COLUMN.test(name) ? [index] : []));
          const named = columns.map(normalizeHeader).filter(Boolean);
          if (!named.length || new Set(named).size !== named.length) {
            failure = "The CSV needs a heading row with unique column names.";
          }
        }
      } else {
        rowCount += 1;
        for (const index of websiteColumns) {
          const value = row[index]?.trim();
          if (!value) continue;
          const seen = websiteEvidence.get(index) || { profile: false, other: false };
          // exports often drop the scheme ("linkedin.com/in/..."); the server adds it back the same way
          if (isLinkedInProfile(/^https?:\/\//i.test(value) ? value : `https://${value}`)) seen.profile = true; else seen.other = true;
          websiteEvidence.set(index, seen);
        }
        const url = row[urlColumn]?.trim();
        if (url && !hasOtherUrl) {
          if (isLinkedInProfile(url)) hasProfile = true;
          else hasOtherUrl = true;
        }
        if (rowCount > PREVIEW_LIMITS.rows) {
          failure = "This preview supports up to 30,000 rows. Split the CSV and choose one part.";
        } else if (row.length > columns.length || row.some((cell) => cell.length > MAX_CELL_LENGTH)) {
          failure = "A row has more cells than its header or contains a cell that is too long.";
        } else if (sample.length < SAMPLE_SIZE) {
          sample.push(row);
        }
      }
      if (failure) parser.abort();
    },
  });

  if (failure) throw new PreviewError(failure);
  if (!columns || !rowCount) throw new PreviewError("This file has no contact rows. Choose a CSV with headings and at least one contact.");
  const headers = columns.map(normalizeHeader);
  const connectionsHeader = headers.includes("first name") && headers.includes("last name") && headers.includes("connected on");
  const mapProfileUrl = connectionsHeader && hasProfile && !hasOtherUrl;
  const standardHeaders = LINKEDIN_EXPORT_HEADERS.every((header) => headers.includes(header));
  const exportMarker = hasNotes || /^connections\.csv$/i.test(fileName);
  const linkedinExport = !hasOtherUrl && (fromZip || (standardHeaders && exportMarker));
  const vcard = /\.vcf$/i.test(fileName);
  const format = linkedinExport ? "linkedin" : vcard ? "vcard" : exportFormat(headers) || "csv";
  // A website column counts as the LinkedIn profile only when every filled value in it is a LinkedIn profile.
  const profileColumn = format === "csv" || format === "linkedin" ? -1
    : websiteColumns.find((index) => websiteEvidence.get(index)?.profile && !websiteEvidence.get(index)?.other) ?? -1;
  return { columns, rowCount, sample, format, delimiter: detectedDelimiter, mapProfileUrl, profileColumn };
}

async function extractConnections(file) {
  if (file.size > PREVIEW_LIMITS.zipMiB * MIB) {
    throw new PreviewError("This ZIP is larger than 64 MiB. Extract Connections.csv on your device and choose that file.");
  }

  const reader = new ZipReader(new BlobReader(file), { useWebWorkers: false });
  const controller = new AbortController();
  try {
    let csvEntry;
    let entries = 0;
    let linkedInProfile = false;
    for await (const entry of reader.getEntriesGenerator()) {
      entries += 1;
      if (entries > MAX_ENTRIES) throw new PreviewError("This ZIP has too many entries. Choose Connections.csv directly.");
      const path = entry.filename.replaceAll("\\", "/");
      if (/^(?:profile|positions)\.csv$/i.test(path.split("/").at(-1))) linkedInProfile = true;
      if (path.split("/").at(-1).toLowerCase() !== "connections.csv") continue;
      const fileType = (entry.unixMode ?? 0) & 0o170000;
      if (entry.directory || entry.symlink || entry.encrypted || (fileType && fileType !== 0o100000)
          || /^(?:\/|[a-z]:)/i.test(path) || path.split("/").includes("..")) {
        throw new PreviewError("Connections.csv must be a regular, unencrypted file inside the archive.");
      }
      if (csvEntry) throw new PreviewError("This ZIP contains more than one Connections.csv. Choose the file you want to preview.");
      csvEntry = entry;
    }
    if (!csvEntry && (linkedInProfile || /^basic_linkedindataexport/i.test(file.name || ""))) {
      // LinkedIn first emails a quick "Basic" archive (profile, positions, skills) that has no connections in it.
      throw new PreviewError("This is LinkedIn’s first, basic archive, which has no connections in it. LinkedIn emails a second "
        + "link to the complete archive, usually within 24 hours: choose that ZIP (or its Connections.csv).");
    }
    if (!csvEntry) throw new PreviewError("This ZIP has no Connections.csv. Choose a LinkedIn connections export.");
    if (csvEntry.uncompressedSize > PREVIEW_LIMITS.csvMiB * MIB) {
      throw new PreviewError("Connections.csv exceeds the 16 MiB preview limit. Split the CSV before previewing it.");
    }

    const chunks = [];
    let size = 0;
    let overLimit = false;
    try {
      await csvEntry.getData(new WritableStream({
        write(chunk) {
          size += chunk.byteLength;
          if (size > PREVIEW_LIMITS.csvMiB * MIB) {
            overLimit = true;
            controller.abort();
            throw new PreviewError("Connections.csv exceeds the 16 MiB preview limit.");
          }
          chunks.push(chunk);
        },
      }), { checkCrc32: true, checkLocalFilename: true, useWebWorkers: false, signal: controller.signal });
    } catch (error) {
      if (overLimit) throw new PreviewError("Connections.csv exceeds the 16 MiB preview limit.");
      throw error;
    }
    return new Blob(chunks);
  } catch (error) {
    if (error instanceof PreviewError) throw error;
    throw new PreviewError("This ZIP could not be read. Download it again or choose Connections.csv directly.");
  } finally {
    await reader.close();
  }
}

export function previewErrorMessage(error) {
  if (error instanceof PreviewError || error instanceof VcardError) return error.message;
  return "This file could not be read. Choose a CSV, a vCard (.vcf) file or a LinkedIn ZIP and try again.";
}

export async function extractCsvText(file) {
  const fromZip = /\.zip$/i.test(file.name);
  const vcard = /\.vcf$/i.test(file.name);
  if (!fromZip && !vcard && !/\.csv$/i.test(file.name)) throw new PreviewError("Choose a .csv file, a .vcf contacts file or a LinkedIn .zip export.");
  const csv = fromZip ? await extractConnections(file) : file;
  if (csv.size > PREVIEW_LIMITS.csvMiB * MIB) throw new PreviewError("This CSV is larger than 16 MiB. Split it and choose one part.");
  let text;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(await csv.arrayBuffer());
  } catch {
    throw new PreviewError("The CSV encoding is unsupported. Save it as UTF-8 and try again.");
  }
  if (text.includes("\0")) throw new PreviewError("This file contains binary data. Choose a UTF-8 CSV.");
  if (vcard) {
    // The same table a CSV would give, so mapping, batching and the server's checks don't change.
    const { columns, rows } = parseVcards(text);
    return { text: Papa.unparse({ fields: columns, data: rows }, { newline: "\r\n" }), fromZip: false };
  }
  return { text, fromZip };
}

export async function computeFileSha256(file) {
  const buffer = await file.arrayBuffer();
  const digest = await crypto.subtle.digest("SHA-256", buffer);
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

export async function extractMappedBatches(file, mapping, delimiter = "", rowsPerBatch = 1000) {
  const { text, fromZip } = await extractCsvText(file);
  const { separator, start } = csvLayout(text, fromZip, delimiter);

  const activeFields = Object.entries(mapping).filter(([, idx]) => Number(idx) >= 0);
  if (!activeFields.some(([field]) => ["name", "firstName", "lastName"].includes(field))) {
    throw new PreviewError("Map at least one name field before uploading.");
  }

  const batches = [];
  let currentBatch = [];
  const encoder = new TextEncoder();
  const envelopeBytes = encoder.encode('{"rows":[]}').length;
  let batchBytes = envelopeBytes;
  let totalBytes = 0;
  let headerSkipped = false;
  let rowCount = 0;
  let failure = null;

  Papa.parse(text.slice(start), {
    delimiter: separator,
    skipEmptyLines: "greedy",
    step({ data: row, errors }, parser) {
      if (errors.some(({ code }) => code !== "UndetectableDelimiter")) {
        failure = "This CSV contains a malformed row.";
        parser.abort();
        return;
      }
      if (!headerSkipped) {
        headerSkipped = true;
        return;
      }
      rowCount += 1;
      const mappedRow = {};
      for (const [field, colIdx] of activeFields) {
        const val = row[colIdx];
        mappedRow[field] = typeof val === "string" ? val.trim().slice(0, 4096) : "";
      }
      const rowBytes = encoder.encode(JSON.stringify(mappedRow)).length;
      if (currentBatch.length && (currentBatch.length >= rowsPerBatch || batchBytes + 1 + rowBytes > MIB)) {
        batches.push(currentBatch);
        currentBatch = [];
        batchBytes = envelopeBytes;
      }
      batchBytes += rowBytes + Number(currentBatch.length > 0);
      currentBatch.push(mappedRow);
      totalBytes += rowBytes + 1;
      if (batchBytes > MIB || totalBytes > 32 * MIB || batches.length >= 512) {
        failure = "The mapped contacts exceed the upload limits. Split the CSV and try again.";
        parser.abort();
      }
    },
  });

  if (failure) throw new PreviewError(failure);
  if (currentBatch.length > 0) {
    batches.push(currentBatch);
  }
  return { batches, rowCount };
}

export async function readNetworkImportPreview(file, delimiter = "") {
  if (!["", ",", ";", "\t", "|"].includes(delimiter)) throw new PreviewError("Choose a supported delimiter.");
  const { text, fromZip } = await extractCsvText(file);
  return parseCsv(text, fromZip, delimiter, file.name);
}

