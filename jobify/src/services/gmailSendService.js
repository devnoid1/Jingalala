import { readStore, writeStore, wait } from "../lib/storage.js";
import { api, isLive } from "../lib/apiClient.js";

/**
 * "Send from my Gmail": outreach leaves from the user's own mailbox (their reputation, Google-signed), and
 * replies come back to their Jingalala inbox AND their Gmail (Reply-To lists both). Send-only Gmail permission,
 * separate from the read-only Gmail sync. Never automatic: send() needs an explicit user click.
 *   getConnection()  -> { status: "connected"|"not_connected"|"needs_reconnect"|"disconnected", email, dailyLimit, available }
 *   connect()        -> redirects to Google (returns to /app/applications?gmailSend=connected)
 *   disconnect()     -> connection state
 *   send({ to, subject, body, applicationId? }) -> { id, to, subject, sentAt, replyTo[], sentToday, dailyLimit }
 * Live: GET /gmail/send, POST /gmail/send/connect -> { url }, DELETE /gmail/send/connection, POST /gmail/send.
 * Errors (ApiError.code): GMAIL_SEND_NOT_CONNECTED, GMAIL_REAUTH_REQUIRED, SEND_LIMIT_REACHED, INVALID_EMAIL.
 */
const DEMO_CONN = { status: "connected", email: "alex.demo@gmail.example", dailyLimit: 25, available: true };

const mock = {
  async getConnection() { return readStore("gmailSend", DEMO_CONN); },
  async connect() { await wait(300); writeStore("gmailSend", DEMO_CONN); return DEMO_CONN; },
  async disconnect() { const c = { ...DEMO_CONN, status: "not_connected", email: null }; writeStore("gmailSend", c); return c; },
  async send({ to, subject }) {
    await wait(500); // demo only: nothing is sent
    return { id: Date.now(), to, subject, sentAt: new Date().toISOString(), replyTo: ["alex.demo.k3m9@mail.jobify.example", DEMO_CONN.email], sentToday: 1, dailyLimit: 25 };
  },
};

const live = {
  getConnection: () => api("/gmail/send"),
  async connect({ keepDraftOpen = false } = {}) {
    // Open during the click so browsers allow the new tab. Keep the draft in the original tab.
    const tab = keepDraftOpen ? window.open("about:blank", "_blank") : null;
    if (keepDraftOpen && !tab) throw new Error("Gmail connection tab was blocked");
    if (tab) tab.opener = null;
    try {
      const { url } = await api("/gmail/send/connect", { method: "POST" });
      (tab || window).location.assign(url);
    } catch (error) {
      tab?.close();
      throw error;
    }
  },
  disconnect: () => api("/gmail/send/connection", { method: "DELETE" }),
  send: ({ to, subject, body, applicationId, expectedSender }) => api("/gmail/send", {
    method: "POST", timeout: 30000,
    body: { to, subject, body, expectedSender, confirm: true, applicationId: applicationId ? Number(applicationId) || null : null },
  }),
};

const impl = () => (isLive() ? live : mock);

export const gmailSendService = {
  getConnection: () => impl().getConnection(),
  connect: (options) => impl().connect(options),
  disconnect: () => impl().disconnect(),
  send: (m) => impl().send(m),
};
