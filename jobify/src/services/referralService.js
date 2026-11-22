import { api, isLive } from "../lib/apiClient.js";
import { clearReferral, pendingReferral } from "../lib/referral.js";
import { wait } from "../lib/storage.js";

/**
 * Referral links. Backend: src/jobify/referrals (router.py).
 *   get()           -> { code, link, signups, paid }   the caller's own link and counts (never names)
 *   claimPending()  -> sends the code kept from a ?ref= link, once, then forgets it; resolves to the status or null
 * /demo or no API: a labelled sample link with zero counts; the API is never called and nothing is claimed.
 */
const DEMO = { code: "demo1234", link: "https://jingalala.work/?ref=demo1234", signups: 0, paid: 0, demo: true };

let claiming = null;

const live = {
  get: () => api("/me/referral"),
  claimPending() {
    const code = pendingReferral();
    if (!code) return Promise.resolve(null);
    claiming ??= api("/me/referral/claim", { method: "POST", body: { code } })
      .then((r) => { clearReferral(); return r.status; })
      // A 4xx means the server answered (bad code, signed out...): forget it. A network error or 5xx: try again next visit.
      .catch((e) => { if (e?.status >= 400 && e.status < 500) clearReferral(); return null; })
      .finally(() => { claiming = null; });
    return claiming;
  },
};

const mock = {
  async get() { await wait(120); return DEMO; },
  claimPending: async () => null,
};

const impl = () => (isLive() ? live : mock);

export const referralService = {
  get: () => impl().get(),
  claimPending: () => impl().claimPending(),
};
