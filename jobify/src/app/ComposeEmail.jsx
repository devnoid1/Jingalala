import React, { useCallback, useEffect, useId, useRef, useState } from "react";
import { Copy, ExternalLink, Mail, Send, ShieldCheck, Unplug } from "lucide-react";
import { gmailSendService } from "../services/gmailSendService.js";
import { inboxService } from "../services/inboxService.js";
import { draftText, gmailComposeUrl, trackedAddress } from "../lib/mailDraft.js";
import { useApp } from "./AppProvider.jsx";
import { Button, Dialog, Field, Input, Textarea } from "./ui.jsx";

const ERRORS = {
  GMAIL_SEND_NOT_CONNECTED: "Connect Gmail for sending first.",
  GMAIL_REAUTH_REQUIRED: "Gmail access expired. Connect it again.",
  GMAIL_SENDER_CHANGED: "The Gmail account changed. Check the From address before sending.",
  SEND_LIMIT_REACHED: "Daily send limit reached. Try again tomorrow.",
  INVALID_EMAIL: "Check the recipient, subject and message.",
  GMAIL_RATE_LIMITED: "Gmail is rate-limiting sends. Try again in a few minutes.",
};

/**
 * Review one message and either send it from connected Gmail or hand it to the user's mail client.
 * Gmail's external compose link can optionally CC the user's Jingalala inbox. The job outreach review
 * owns its drafts so edits survive closing this composer or connecting Gmail in a separate tab.
 */
export default function ComposeEmail({ open, onClose, application, onSent, initial, draft, onDraftChange, simulate = false, recipientNote }) {
  const { toast } = useApp();
  const [conn, setConn] = useState(null);
  const [inbox, setInbox] = useState(null);
  const [localForm, setLocalForm] = useState({ to: "", subject: "", body: "" });
  const [track, setTrack] = useState(true);
  const [busy, setBusy] = useState(false);
  const [checkingConnection, setCheckingConnection] = useState(false);
  const [confirmingDisconnect, setConfirmingDisconnect] = useState(false);
  const connectionCheck = useRef(null);
  const sending = useRef(false);
  const fieldId = useId();
  const form = draft || localForm;
  const reviewingDraft = !!onDraftChange;

  const refreshConnection = useCallback(async () => {
    const check = {};
    connectionCheck.current = check;
    setCheckingConnection(true);
    const connection = await gmailSendService.getConnection()
      .catch(() => ({ status: "not_connected", available: false }));
    if (connectionCheck.current !== check) return;
    connectionCheck.current = null;
    setConn(connection);
    setCheckingConnection(false);
  }, []);

  useEffect(() => {
    if (!open) return;
    let active = true;
    if (!reviewingDraft) setLocalForm({ to: initial?.to || "", subject: initial?.subject || "", body: initial?.body || "" });
    setConn(null); setInbox(null); setTrack(!reviewingDraft); setConfirmingDisconnect(false);
    if (simulate) {
      setConn({ status: "connected" });
      setCheckingConnection(false);
      return;
    }
    refreshConnection();
    inboxService.getInbox().then((value) => { if (active) setInbox(value); }).catch(() => {});
    if (reviewingDraft) window.addEventListener("focus", refreshConnection);
    return () => {
      active = false;
      connectionCheck.current = null;
      window.removeEventListener("focus", refreshConnection);
    };
  }, [open, initial, reviewingDraft, simulate, refreshConnection]);

  const set = (k) => (e) => {
    const next = { ...form, [k]: e.target.value };
    if (onDraftChange) onDraftChange(next);
    else setLocalForm(next);
  };
  const connected = conn?.status === "connected" && (simulate || !!conn.email);
  const filled = form.to.trim() && form.subject.trim() && form.body.trim();
  const cc = track && inbox?.address ? trackedAddress(inbox.address, application?.id) : "";
  const composeUrl = filled ? gmailComposeUrl({ ...form, cc, authuser: connected ? conn.email : "" }) : null;
  const mailtoUrl = reviewingDraft && composeUrl && !simulate
    ? `mailto:${encodeURIComponent(form.to).replace("%40", "@")}?subject=${encodeURIComponent(form.subject)}&body=${encodeURIComponent(form.body)}`
    : null;

  const send = async () => {
    if (sending.current || connectionCheck.current || checkingConnection || !connected || !filled) return;
    sending.current = true;
    setBusy(true);
    try {
      const result = simulate ? null : await gmailSendService.send({
        ...form, to: form.to.trim(), subject: form.subject.trim(), applicationId: application?.id, expectedSender: conn.email,
      });
      toast(simulate ? "Demo send complete. No email was sent."
        : `Sent to ${form.to.trim()} from your Gmail.${result?.replyTo?.length > 1 ? " Replies can reach your Jingalala inbox." : ""}`);
      onSent?.(); onClose();
    } catch (e) {
      toast(ERRORS[e?.code] || "Couldn’t confirm the send. Check Gmail’s Sent folder before retrying.", "error");
      if (["GMAIL_REAUTH_REQUIRED", "GMAIL_SENDER_CHANGED", "GMAIL_SEND_NOT_CONNECTED"].includes(e?.code)) refreshConnection();
    } finally { sending.current = false; setBusy(false); }
  };

  // Revokes Jingalala's access at Google and clears the stored token (server: DELETE /gmail/send/connection).
  const disconnect = async () => {
    setBusy(true);
    try {
      const connection = await gmailSendService.disconnect();
      connectionCheck.current = null;
      setCheckingConnection(false);
      setConn(connection);
      setConfirmingDisconnect(false);
      toast("Gmail disconnected. Jingalala can no longer send from your account.");
    } catch {
      toast("Couldn’t disconnect Gmail. Try again, or remove Jingalala at myaccount.google.com/permissions.", "error");
    } finally { setBusy(false); }
  };

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(draftText(form));
      toast("Email copied. Paste it into your mail app and send it from there.");
    } catch { toast("Couldn’t copy. Select the text and copy it manually.", "error"); }
  };

  const openInGmail = () => {
    window.open(composeUrl, "_blank", "noopener,noreferrer");
    toast("Opened in Gmail. Review it and press Send there.");
  };

  return (
    <Dialog open={open} onClose={() => { if (!sending.current) onClose(); }} side width={560} title={application ? `Email ${application.company}` : "Write an email"}
      footer={conn === null ? null : (
        <div className="w-full flex flex-col gap-2">
          <div className="flex flex-wrap items-center justify-end gap-2">
            <Button variant="ghost" onClick={onClose} disabled={busy}>{reviewingDraft ? "Back to drafts" : "Cancel"}</Button>
            <Button variant="outline" onClick={copy} disabled={!filled || busy}><Copy className="w-3.5 h-3.5" />Copy</Button>
            {reviewingDraft && !simulate && <Button variant="outline" disabled={busy || !mailtoUrl} onClick={() => window.location.assign(mailtoUrl)}>
              <Mail className="w-3.5 h-3.5" />Open in mail app
            </Button>}
            {!simulate && <Button variant="outline" onClick={openInGmail} disabled={!composeUrl || busy || checkingConnection}
              title={filled && !composeUrl ? "This message is too long for a link. Use Copy." : undefined}>
              <ExternalLink className="w-3.5 h-3.5" />Open in Gmail
            </Button>}
            {connected
              ? <Button onClick={send} disabled={busy || !filled || checkingConnection}><Send className="w-3.5 h-3.5" />{busy ? "Sending…" : simulate ? "Simulate send" : "Send from my Gmail"}</Button>
              : conn.available !== false && (
                <Button disabled={checkingConnection} onClick={() => gmailSendService.connect({ keepDraftOpen: reviewingDraft }).catch(() => toast("Couldn’t open the Gmail connection. Check your browser and try again.", "error"))}>
                  <Mail className="w-3.5 h-3.5" />Connect Gmail to send
                </Button>
              )}
          </div>
          <span className="text-[12px] text-muted flex items-center gap-1.5 justify-end"><ShieldCheck className="w-3.5 h-3.5" />{simulate ? "Demo messages stay here." : "Nothing is sent unless you press Send."}</span>
        </div>
      )}>
      {conn === null ? <p role="status" className="text-sm text-muted">Loading email options…</p> : (
        <div className="flex flex-col gap-3 text-[13.5px]">
          <p className="text-[12.5px] text-muted">
            {simulate ? "This draft uses sample data. The send step is a simulation." : connected
              ? `From ${conn.email}. Send from my Gmail sets this Gmail and your Jingalala inbox, when available, as reply addresses. Limit ${conn.dailyLimit} emails per day.`
              : "Emails go out from your own mailbox, so they look like they come from you. Use Open in Gmail or Copy, or connect Gmail so Jingalala can send for you (send-only; it can’t read your mail)."}
            {conn.status === "needs_reconnect" && " Your Gmail access expired, so connect it again to send from Jingalala."}
          </p>
          {checkingConnection && <p role="status" className="text-[12px] text-muted">Checking your Gmail connection…</p>}
          {connected && !simulate && (
            <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
              {confirmingDisconnect ? (
                <>
                  <span className="text-muted">Stop Jingalala sending from {conn.email}? This revokes its access at Google.</span>
                  <Button size="sm" variant="danger" onClick={disconnect} disabled={busy || checkingConnection}>{busy ? "Disconnecting…" : "Yes, disconnect"}</Button>
                  <Button size="sm" variant="ghost" onClick={() => setConfirmingDisconnect(false)} disabled={busy}>Keep connected</Button>
                </>
              ) : (
                <Button size="sm" variant="outline" onClick={() => setConfirmingDisconnect(true)}><Unplug className="w-3.5 h-3.5" />Disconnect Gmail</Button>
              )}
            </div>
          )}
          {!connected && !simulate && <p className="text-[12px] text-muted">{reviewingDraft && conn.available !== false && "After connecting Gmail, return to this tab to send your draft. "}Open in Gmail uses the Google account your browser is signed in to first. If you use several, pick the right one in Gmail or use Copy.</p>}
          <Field label="To" htmlFor={`${fieldId}-to`} hint={recipientNote}><Input id={`${fieldId}-to`} type="email" value={form.to} onChange={set("to")} readOnly={reviewingDraft || busy} placeholder="founder@company.com" autoComplete="off" /></Field>
          <Field label="Subject" htmlFor={`${fieldId}-subject`}><Input id={`${fieldId}-subject`} value={form.subject} onChange={set("subject")} readOnly={busy} maxLength={300} /></Field>
          <Field label="Message" htmlFor={`${fieldId}-body`} hint="Plain text. Write it yourself or edit your draft: only claim what’s true.">
            <Textarea id={`${fieldId}-body`} value={form.body} onChange={set("body")} readOnly={busy} className="min-h-[220px]" maxLength={10000} />
          </Field>
          {(!connected || reviewingDraft) && !simulate && inbox?.address && (
            <label className="flex items-start gap-2 text-[12.5px] cursor-pointer">
              <input type="checkbox" className="mt-0.5" checked={track} onChange={(e) => setTrack(e.target.checked)} />
              <span>When you choose Open in Gmail, CC <b className="font-medium break-all">{trackedAddress(inbox.address, application?.id)}</b> so a Reply all reaches your Jingalala inbox.</span>
            </label>
          )}
        </div>
      )}
    </Dialog>
  );
}
