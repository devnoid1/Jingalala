import React, { useEffect, useId, useRef, useState } from "react";
import { ArrowUp, FileText, Linkedin, Plus, Square, Type, Upload, X } from "lucide-react";
import { cn } from "../../lib/utils.js";

/**
 * The one input of the Resume workspace, shaped like a chat composer: a "+" menu on the left (attach a file, paste text,
 * LinkedIn export), an auto-growing text box, and one round action button. It only collects input and reports it through
 * `onSend`; what a send means (a question, pasted resume text, an upload) is decided by the workspace.
 *
 * Props
 *   value / onChange         the text
 *   attachment               { name, size } | null  - a staged file, shown as a removable chip
 *   onUpload() / onLinkedIn()  menu actions; the workspace owns the hidden file inputs (the empty-state rows open them too)
 *   onClearAttachment()
 *   mode                     "ask" | "paste"
 *   onModeChange(mode)
 *   onSend()                 Enter or the send button
 *   onStop()                 shown instead of send while `busy` and `canStop`
 *   busy / canStop / disabled
 *   placeholder, hint
 */
export const RESUME_ACCEPT = ".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain";

const kb = (n) => (n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1000))} KB`);

export default function Composer({
  value, onChange, attachment, onUpload, onLinkedIn, onClearAttachment, mode, onModeChange,
  onSend, onStop, busy, canStop, disabled, placeholder, hint, inputRef,
}) {
  const [menu, setMenu] = useState(false);
  const ownRef = useRef(null);
  const taRef = inputRef || ownRef;
  const menuRef = useRef(null);
  const plusRef = useRef(null);
  const id = useId();

  // Grow with the text up to a cap, then scroll.
  useEffect(() => {
    const el = taRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, mode === "paste" ? 260 : 180)}px`;
  }, [value, mode, placeholder, attachment, taRef]);

  // Close the menu on outside click or Escape, and give focus back to the "+" button.
  useEffect(() => {
    if (!menu) return undefined;
    const down = (e) => { if (!menuRef.current?.contains(e.target) && !plusRef.current?.contains(e.target)) setMenu(false); };
    const key = (e) => { if (e.key === "Escape") { setMenu(false); plusRef.current?.focus(); } };
    document.addEventListener("mousedown", down);
    document.addEventListener("keydown", key);
    menuRef.current?.querySelector("button")?.focus();
    return () => { document.removeEventListener("mousedown", down); document.removeEventListener("keydown", key); };
  }, [menu]);

  const canSend = !disabled && !busy && (attachment || value.trim().length > 0);
  const onKey = (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (canSend) onSend();
    }
  };

  const item = "w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-[13.5px] text-ink text-left hover:bg-cream focus-visible:bg-cream";

  return (
    <div>
      <div className={cn(
        "relative rounded-[26px] border border-line-strong bg-white shadow-[0_2px_14px_-4px_rgba(20,24,28,0.12)] transition-colors",
        "focus-within:border-ink hover:border-ink-2 focus-within:hover:border-ink",
      )}>
        {(attachment || mode === "paste") && (
          <div className="flex flex-wrap gap-2 px-3 pt-3">
            {attachment && (
              <span className="inline-flex items-center gap-2.5 max-w-full rounded-xl border border-line bg-cream pl-2 pr-1 py-1.5">
                <span className="w-8 h-8 rounded-lg bg-brand text-white flex items-center justify-center shrink-0"><FileText className="w-4 h-4" aria-hidden="true" /></span>
                <span className="min-w-0 leading-tight">
                  <span className="block text-[13px] font-medium truncate max-w-[220px]">{attachment.name}</span>
                  <span className="block text-[11.5px] text-muted">{kb(attachment.size)}</span>
                </span>
                <button type="button" onClick={onClearAttachment} aria-label={`Remove ${attachment.name}`} className="w-8 h-8 rounded-lg hover:bg-cream-2 flex items-center justify-center text-muted hover:text-ink">
                  <X className="w-4 h-4" />
                </button>
              </span>
            )}
            {mode === "paste" && !attachment && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-cream pl-3 pr-1 h-8 text-[12.5px] font-medium">
                <Type className="w-3.5 h-3.5 text-muted" aria-hidden="true" />Pasting resume text
                <button type="button" onClick={() => onModeChange("ask")} aria-label="Stop pasting resume text" className="w-6 h-6 rounded-full hover:bg-cream-2 flex items-center justify-center text-muted hover:text-ink"><X className="w-3.5 h-3.5" /></button>
              </span>
            )}
          </div>
        )}

        <label htmlFor={id} className="sr-only">{mode === "paste" ? "Paste your resume text" : "Message"}</label>
        <textarea
          id={id}
          ref={taRef}
          rows={1}
          value={value}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKey}
          readOnly={!!attachment}
          placeholder={attachment ? "Press send to read this resume" : placeholder}
          className="block w-full resize-none bg-transparent px-[58px] pt-[15px] pb-[13px] text-[15.5px] leading-[1.45] text-ink placeholder:text-muted focus-visible:!outline-none disabled:opacity-60"
          style={{ minHeight: 54 }}
        />

        <div className="absolute left-2 bottom-2">
          <button
            ref={plusRef} type="button" onClick={() => setMenu((m) => !m)} disabled={disabled || busy}
            aria-label="Add a resume" aria-haspopup="menu" aria-expanded={menu}
            className="w-[38px] h-[38px] rounded-full flex items-center justify-center text-ink-2 hover:bg-cream disabled:opacity-40 [@media(pointer:coarse)]:w-11 [@media(pointer:coarse)]:h-11"
          >
            <Plus className="w-5 h-5" aria-hidden="true" />
          </button>
          {menu && (
            <div ref={menuRef} role="menu" aria-label="Add a resume" className="absolute left-0 bottom-full mb-2 w-[300px] max-w-[calc(100vw-48px)] rounded-2xl border border-line bg-white p-1.5 shadow-lg z-20">
              <button type="button" role="menuitem" className={item} onClick={() => { setMenu(false); onUpload(); }}>
                <Upload className="w-4 h-4 text-ink-2 shrink-0" aria-hidden="true" />
                <span><span className="block font-medium">Upload resume</span><span className="block text-[12px] text-muted">PDF, Word or text · up to 1.5 MB</span></span>
              </button>
              <button type="button" role="menuitem" className={item} onClick={() => { setMenu(false); onModeChange("paste"); taRef.current?.focus(); }}>
                <Type className="w-4 h-4 text-ink-2 shrink-0" aria-hidden="true" />
                <span><span className="block font-medium">Paste resume text</span><span className="block text-[12px] text-muted">Copy it from anywhere</span></span>
              </button>
              <button type="button" role="menuitem" className={item} onClick={() => { setMenu(false); onLinkedIn(); }}>
                <Linkedin className="w-4 h-4 text-ink-2 shrink-0" aria-hidden="true" />
                <span><span className="block font-medium">LinkedIn export</span><span className="block text-[12px] text-muted">Your own data download (.zip) · free</span></span>
              </button>
            </div>
          )}
        </div>

        <div className="absolute right-2 bottom-2">
          {busy && canStop ? (
            <button type="button" onClick={onStop} aria-label="Stop generating" className="w-[38px] h-[38px] rounded-full bg-ink text-white flex items-center justify-center hover:opacity-90 [@media(pointer:coarse)]:w-11 [@media(pointer:coarse)]:h-11">
              <Square className="w-3.5 h-3.5 fill-current" aria-hidden="true" />
            </button>
          ) : (
            <button type="button" onClick={onSend} disabled={!canSend} aria-label={attachment ? "Send resume" : mode === "paste" ? "Read pasted text" : "Send message"}
              className="w-[38px] h-[38px] rounded-full bg-brand text-white flex items-center justify-center hover:bg-brand-hover disabled:bg-line disabled:text-faint [@media(pointer:coarse)]:w-11 [@media(pointer:coarse)]:h-11 transition-colors">
              <ArrowUp className="w-[18px] h-[18px]" strokeWidth={2.4} aria-hidden="true" />
            </button>
          )}
        </div>
      </div>
      {hint && <p className="mt-2 px-4 text-center text-[12px] leading-snug text-muted">{hint}</p>}
    </div>
  );
}
