import React, { useEffect, useRef, useState } from "react";
import { LogOut, Trash2 } from "lucide-react";
import { useAuthState } from "../lib/auth.jsx";
import { fromAuthUser } from "../services/authService.js";
import { deleteAccount } from "../services/accountService.js";
import { setLiveMode } from "../lib/apiClient.js";

/** Account menu (avatar, email, sign out, delete account), in its own chunk so the marketing page only pays for it when a signed-in user is present. */
export default function AccountButton() {
  const { user: raw, signOut } = useAuthState();
  const user = fromAuthUser(raw);
  const [open, setOpen] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const box = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => { if (box.current && !box.current.contains(e.target)) { setOpen(false); setConfirming(false); } };
    const esc = (e) => { if (e.key === "Escape") { setOpen(false); setConfirming(false); } };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("pointerdown", close); document.removeEventListener("keydown", esc); };
  }, [open]);

  if (!user) return null;
  const initial = (user.name || user.email || "?").trim().charAt(0).toUpperCase();

  const remove = async () => {
    setBusy(true); setError("");
    try {
      setLiveMode(true);   // this is the signed-in workspace; the API client refuses to call the server otherwise
      await deleteAccount(typed.trim());
      await signOut();
    } catch (e) {
      setError(e?.message || "Couldn't delete the account. Try again.");
      setBusy(false);
    }
  };

  return (
    <div className="relative" ref={box}>
      <button type="button" onClick={() => setOpen((v) => !v)} aria-haspopup="menu" aria-expanded={open} aria-label="Account menu"
        className="h-8 w-8 rounded-full overflow-hidden bg-[#141414] text-white text-[13px] font-medium grid place-items-center">
        {user.avatar ? <img src={user.avatar} alt="" referrerPolicy="no-referrer" className="h-full w-full object-cover" /> : initial}
      </button>
      {open && (
        <div role="menu" className="absolute right-0 mt-2 w-[280px] rounded-xl border border-[#E7E7E7] bg-white p-3 shadow-lg text-[13px] z-50">
          <p className="font-medium truncate">{user.name}</p>
          <p className="text-[#707070] truncate">{user.email}</p>
          {!confirming ? (
            <div className="mt-3 flex flex-col gap-1 border-t border-[#EEE] pt-2">
              <button type="button" role="menuitem" onClick={signOut} className="flex items-center gap-2 h-9 px-2 rounded-lg hover:bg-[#F4F4F4] text-left">
                <LogOut className="w-4 h-4" aria-hidden="true" /> Sign out
              </button>
              <button type="button" role="menuitem" onClick={() => setConfirming(true)} className="flex items-center gap-2 h-9 px-2 rounded-lg hover:bg-[#FDECEC] text-[#B42318] text-left">
                <Trash2 className="w-4 h-4" aria-hidden="true" /> Delete account…
              </button>
            </div>
          ) : (
            <div className="mt-3 border-t border-[#EEE] pt-3">
              <p className="text-[12.5px] text-[#444]">This permanently deletes your profile, applications, inbox and resumes. It can't be undone. Type <b>{user.email}</b> to confirm.</p>
              <input value={typed} onChange={(e) => setTyped(e.target.value)} aria-label="Type your email to confirm" autoComplete="off"
                className="mt-2 h-9 w-full rounded-lg border border-[#D8D8D8] px-2 text-[13px]" />
              {error && <p role="alert" className="mt-2 text-[12px] text-[#B42318]">{error}</p>}
              <div className="mt-3 flex gap-2">
                <button type="button" onClick={() => { setConfirming(false); setTyped(""); setError(""); }} className="h-9 flex-1 rounded-lg border border-[#E7E7E7] hover:bg-[#F4F4F4]">Cancel</button>
                <button type="button" onClick={remove} disabled={busy || typed.trim().toLowerCase() !== user.email.toLowerCase()}
                  className="h-9 flex-1 rounded-lg bg-[#B42318] text-white disabled:opacity-40">{busy ? "Deleting…" : "Delete"}</button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
