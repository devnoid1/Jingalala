import { test } from "node:test";
import assert from "node:assert/strict";
import { BlobWriter, TextReader, ZipWriter } from "@zip.js/zip.js/index-native.js";
import { computeFileSha256, extractMappedBatches, readNetworkImportPreview } from "../src/lib/networkImportPreview.js";

const csv = (text, name = "contacts.csv") => new File([text], name);

async function archive(entries) {
  const writer = new ZipWriter(new BlobWriter(), { useWebWorkers: false });
  for (const [name, text, options] of entries) await writer.add(name, new TextReader(text), options);
  return new File([await writer.close()], "LinkedIn.zip");
}

test("computeFileSha256 calculates expected hex digest", async () => {
  const file = csv("hello world\n");
  const digest = await computeFileSha256(file);
  assert.equal(typeof digest, "string");
  assert.equal(digest.length, 64);
  assert.match(digest, /^[0-9a-f]{64}$/);
});

test("extractMappedBatches chunks rows with exact mapped field keys", async () => {
  const text = "Full Name,Organization,Role\n"
    + "Alice,Acme Corp,Engineer\n"
    + "Bob,Beta Inc,Designer\n"
    + "Carol,Charlie LLC,Manager\n"
    + "David,Delta Co,Lead\n"
    + "Eve,Echo Ltd,Director\n";
  const file = csv(text);
  const mapping = { name: 0, company: 1, title: 2, email: -1 };
  const { batches, rowCount } = await extractMappedBatches(file, mapping, ",", 2);

  assert.equal(rowCount, 5);
  assert.equal(batches.length, 3);
  assert.equal(batches[0].length, 2);
  assert.equal(batches[1].length, 2);
  assert.equal(batches[2].length, 1);

  // Assert exact keys on every row
  for (const batch of batches) {
    for (const row of batch) {
      assert.deepEqual(Object.keys(row).sort(), ["company", "name", "title"]);
    }
  }

  assert.equal(batches[0][0].name, "Alice");
  assert.equal(batches[0][0].company, "Acme Corp");
  assert.equal(batches[0][0].title, "Engineer");
  assert.equal(batches[2][0].name, "Eve");
});

test("extractMappedBatches works with LinkedIn ZIP archive", async () => {
  const linkedin = "First Name,Last Name,Company,Position\r\n"
    + "Amita,Sén,Example Labs,Engineer\r\n"
    + "Nia,Mori,Design Co,Product\r\n";
  const file = await archive([
    ["archive/Connections.csv", "Notes:\r\nExported connections\r\n\r\n" + linkedin],
  ]);
  const mapping = { firstName: 0, lastName: 1, company: 2, title: 3 };
  const { batches, rowCount } = await extractMappedBatches(file, mapping, ",", 10);

  assert.equal(rowCount, 2);
  assert.equal(batches.length, 1);
  assert.equal(batches[0][0].firstName, "Amita");
  assert.equal(batches[0][0].lastName, "Sén");
  assert.equal(batches[0][1].firstName, "Nia");
});

test("treats a Notes column as a CSV heading in preview and staging", async () => {
  const file = csv("Notes:,Full Name\nContacted,Example Person\n");
  const preview = await readNetworkImportPreview(file);
  assert.equal(preview.format, "csv");
  assert.deepEqual(preview.columns, ["Notes:", "Full Name"]);
  const { batches, rowCount } = await extractMappedBatches(file, { name: 1 }, preview.delimiter);
  assert.equal(rowCount, 1);
  assert.deepEqual(batches, [[{ name: "Example Person" }]]);
});

test("extractMappedBatches rejects mapping without any name field", async () => {
  const file = csv("Company,Title\nAcme,Dev\n");
  const mapping = { company: 0, title: 1 };
  await assert.rejects(extractMappedBatches(file, mapping), /Map at least one name field/);
});

test("keeps each serialized request under 1 MiB with multibyte contact data", async () => {
  const value = "\u{1F642}".repeat(1000);
  const file = csv("Name\n" + Array(320).fill(value).join("\n"));
  const { batches } = await extractMappedBatches(file, { name: 0 }, ",");
  assert.ok(batches.length > 1);
  assert.equal(batches.flat().length, 320);
  for (const rows of batches) assert.ok(Buffer.byteLength(JSON.stringify({ rows })) <= 1024 ** 2);
});
