import React, { useEffect, useState } from "react";
import { Copy, ExternalLink, Mail, Send, ShieldCheck, Unplug } from "lucide-react";
import { gmailSendService } from "../services/gmailSendService.js";
import { inboxService } from "../services/inboxService.js";
import { draftText, gmailComposeUrl, trackedAddress } from "../lib/mailDraft.js";
import { useApp } from "./AppProvider.jsx";
import { Button, Dialog, Field, Input, Textarea } from "./ui.jsx";

const ERRORS = {
  GMAIL_SEND_NOT_CONNECTED: "Connect Gmail for sending first.",
  GMAIL_REAUTH_REQUIRED: "Gmail access expired. Connect it again.",
  SEND_LIMIT_REACHED: "Daily send limit reached. Try again tomorrow.",
  INVALID_EMAIL: "Check the recipient, subject and message.",
  GMAIL_RATE_LIMITED: "Gmail is rate-limiting sends. Try again in a few minutes.",
};

/**
 * Write an email and get it out three ways, all with the user's own mailbox:
 *   1. "Send from my Gmail": Jingalala sends it through the user's connected Gmail (send-only permission).
 *   2. "Open in Gmail": Gmail's compose window, prefilled; the user presses Send there (no permission needed).
 *   3. "Copy": the text, for any other mail app.
 * Nothing is ever sent automatically. Options 2 and 3 can't set Reply-To, so by default they add the user's
 * Jingalala address to Cc (tagged with the application) so replies are tracked; the user can untick it.
 */
export default function ComposeEmail({ open, onClose, application, onSent, initial }) {
  const { toast } = useApp();
  const [conn, setConn] = useState(null);
  const [inbox, setInbox] = useState(null);
  const [form, setForm] = useState({ to: "", subject: "", body: "" });
  const [track, setTrack] = useState(true);
  const [busy, setBusy] = useState(false);
  const [confirmingDisconnect, setConfirmingDisconnect] = useState(false);

  useEffect(() => {
    if (!open) return;
    setForm({ to: initial?.to || "", subject: initial?.subject || "", body: initial?.body || "" });
    setConn(null); setInbox(null); setTrack(true); setConfirmingDisconnect(false);
    gmailSendService.getConnection().then(setConn).catch(() => setConn({ status: "not_connected", available: false }));
    inboxService.getInbox().then(setInbox).catch(() => setInbox(null));
  }, [open, initial]);

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const connected = conn?.status === "connected";
  const filled = form.to.trim() && form.subject.trim() && form.body.trim();
  const cc = track && inbox?.address ? trackedAddress(inbox.address, application?.id) : "";
  const composeUrl = filled ? gmailComposeUrl({ ...form, cc, authuser: connected ? conn.email : "" }) : null;

  const send = async () => {
    setBusy(true);
    try {
      await gmailSendService.send({ ...form, to: form.to.trim(), subject: form.subject.trim(), applicationId: application?.id });
      toast(`Sent to ${form.to.trim()} from your Gmail.${inbox?.address ? " Replies will show up in your Jingalala inbox." : ""}`);
      onSent?.(); onClose();
    } catch (e) {
      toast(ERRORS[e?.code] || "Couldn't send the email. Try again.", "error");
      if (e?.code === "GMAIL_REAUTH_REQUIRED") gmailSendService.getConnection().then(setConn).catch(() => {});
    } finally { setBusy(false); }
  };

  // Revokes Jingalala's access at Google and clears the stored token (server: DELETE /gmail/send/connection).
  const disconnect = async () => {
    setBusy(true);
    try {
      setConn(await gmailSendService.disconnect());
      setConfirmingDisconnect(false);
      toast("Gmail disconnected. Jingalala can no longer send from your account.");
    } catch {
      toast("Couldn't disconnect Gmail. Try again, or remove Jingalala at myaccount.google.com/permissions.", "error");
    } finally { setBusy(false); }
  };

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(draftText(form));
      toast("Email copied. Paste it into your mail app and send it from there.");
    } catch { toast("Couldn't copy. Select the text and copy it manually.", "error"); }
  };

  const openInGmail = () => {
    window.open(composeUrl, "_blank", "noopener,noreferrer");
    toast("Opened in Gmail. Review it and press Send there.");
  };

  return (
    <Dialog open={open} onClose={onClose} side width={560} title={application ? `Email ${application.company}` : "Write an email"}
      footer={conn === null ? null : (
        <div className="w-full flex flex-col gap-2">
          <div className="flex flex-wrap items-center justify-end gap-2">
            <Button variant="ghost" onClick={onClose}>Cancel</Button>
            <Button variant="outline" onClick={copy} disabled={!filled}><Copy className="w-3.5 h-3.5" />Copy</Button>
            <Button variant="outline" onClick={openInGmail} disabled={!composeUrl}
              title={filled && !composeUrl ? "This message is too long for a link. Use Copy." : undefined}>
              <ExternalLink className="w-3.5 h-3.5" />Open in Gmail
            </Button>
            {connected
              ? <Button onClick={send} disabled={busy || !filled}><Send className="w-3.5 h-3.5" />{busy ? "Sending…" : "Send from my Gmail"}</Button>
              : conn.available !== false && (
                <Button onClick={() => gmailSendService.connect().catch(() => toast("Couldn't start the Gmail connection. Try again.", "error"))}>
                  <Mail className="w-3.5 h-3.5" />Connect Gmail to send
                </Button>
              )}
          </div>
          <span className="text-[12px] text-muted flex items-center gap-1.5 justify-end"><ShieldCheck className="w-3.5 h-3.5" />Nothing is sent unless you press Send.</span>
        </div>
      )}>
      {conn === null ? null : (
        <div className="flex flex-col gap-3 text-[13.5px]">
          <p className="text-[12.5px] text-muted">
            {connected
              ? `From ${conn.email}. ${inbox?.address ? "Replies go to your Jingalala inbox and to this Gmail." : "Replies come to this Gmail."} Limit ${conn.dailyLimit} emails per day.`
              : "Emails go out from your own mailbox, so they look like they come from you. Use Open in Gmail or Copy, or connect Gmail so Jingalala can send for you (send-only; it can't read your mail)."}
            {conn.status === "needs_reconnect" && " Your Gmail access expired, so connect it again to send from Jingalala."}
          </p>
          {connected && (
            <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
              {confirmingDisconnect ? (
                <>
                  <span className="text-muted">Stop Jingalala sending from {conn.email}? This revokes its access at Google.</span>
                  <Button size="sm" variant="danger" onClick={disconnect} disabled={busy}>{busy ? "Disconnecting…" : "Yes, disconnect"}</Button>
                  <Button size="sm" variant="ghost" onClick={() => setConfirmingDisconnect(false)} disabled={busy}>Keep connected</Button>
                </>
              ) : (
                <Button size="sm" variant="outline" onClick={() => setConfirmingDisconnect(true)}><Unplug className="w-3.5 h-3.5" />Disconnect Gmail</Button>
              )}
            </div>
          )}
          {!connected && <p className="text-[12px] text-muted">Open in Gmail uses the Google account your browser is signed in to first. If you use several, pick the right one in Gmail or use Copy.</p>}
          <Field label="To"><Input type="email" value={form.to} onChange={set("to")} placeholder="founder@company.com" autoComplete="off" /></Field>
          <Field label="Subject"><Input value={form.subject} onChange={set("subject")} maxLength={300} /></Field>
          <Field label="Message" hint="Plain text. Write it yourself or edit your draft: only claim what's true.">
            <Textarea value={form.body} onChange={set("body")} className="min-h-[220px]" maxLength={10000} />
          </Field>
          {!connected && inbox?.address && (
            <label className="flex items-start gap-2 text-[12.5px] cursor-pointer">
              <input type="checkbox" className="mt-0.5" checked={track} onChange={(e) => setTrack(e.target.checked)} />
              <span>Track replies in Jingalala: adds <b className="font-medium break-all">{trackedAddress(inbox.address, application?.id)}</b> to Cc in Gmail, so a "Reply all" reaches your inbox here. A plain Reply won't, so untick this if you'd rather the recipient doesn't see it.</span>
            </label>
          )}
        </div>
      )}
    </Dialog>
  );
}
