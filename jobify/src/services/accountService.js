import { api, isLive } from "../lib/apiClient.js";

/**
 * Permanently delete the signed-in user's account and all their data (profile, applications, inbox, resume, ...).
 * The caller must pass the account email typed by the user; the server checks it again.
 */
export async function deleteAccount(confirmEmail) {
  if (!isLive()) throw new Error("Account deletion is only available in your signed-in workspace.");
  return api("/auth/account/delete", { method: "POST", body: { confirm: confirmEmail } });
}
