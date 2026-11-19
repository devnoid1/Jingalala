import { api, isLive } from "../lib/apiClient.js";
import { wait } from "../lib/storage.js";
import { demoAnswer } from "../mocks/help.js";
import { mapHelpAnswer } from "./mappers/help.js";

/**
 * HelpService contract.
 *   ask(question, { base, signal }) -> { answer, answered, mode, refusal, sources[{n,title,link}], support }
 *   isLive() -> true when answers come from the API
 * Live (/app + API): POST /help/ask. The server answers only from Jingalala's own help text, cites it, refuses anything else
 *   and falls back to the vetted text if its model is down. It sees no account data, charges no credits and changes nothing.
 *   Errors are ApiError (429 rate limit, 503 BUSY / unavailable, 401): the widget turns them into plain sentences.
 * /demo or no API: the public FAQ entry that best matches (mocks/help.js). No API call, no AI.
 */
export const helpService = {
  isLive: () => isLive(),
  async ask(question, { base = "/app", signal } = {}) {
    if (!isLive()) {
      await wait(450);
      if (signal?.aborted) throw new DOMException("Stopped", "AbortError");
      return mapHelpAnswer(demoAnswer(question), base);
    }
    // 30 s: the server needs ~1 s to find the passages and up to ~15 s for the model before it falls back to the stored text.
    return mapHelpAnswer(await api("/help/ask", { method: "POST", body: { question }, signal, timeout: 30000 }), base);
  },
};
