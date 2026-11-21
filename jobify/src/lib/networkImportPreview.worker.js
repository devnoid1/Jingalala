import { previewErrorMessage, readNetworkImportPreview } from "./networkImportPreview.js";

self.onmessage = async ({ data: { file, delimiter } }) => {
  try {
    self.postMessage({ preview: await readNetworkImportPreview(file, delimiter) });
  } catch (error) {
    self.postMessage({ error: previewErrorMessage(error) });
  }
};
