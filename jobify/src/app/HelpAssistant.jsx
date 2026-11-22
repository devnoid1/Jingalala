import React, { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { LifeBuoy, Send, X, RotateCcw, ExternalLink, Mail } from "lucide-react";
import { useApp } from "./AppProvider.jsx";
import { helpService } from "../services/helpService.js";
import { helpErrorText } from "../services/mappers/help.js";
import { cn } from "../lib/utils.js";

/**
 * The in-app help assistant: a launcher and a small chat panel in the corner of every workspace screen (/app and /demo).
 * It answers only questions about using Jingalala, from Jingalala's own help text (see src/jobify/help/ in the backend);
 * anything else gets a plain refusal plus the support contact. It sees no account data, charges no credits and changes nothing.
 *
 * The conversation lives in this component's state (it stays mounted while the user moves between screens) and is never
 * stored: closing the tab clears it. Answers are plain text and are rendered as text, never as HTML.
 */
const MAX_LEN = 500;
const MIN_LEN = 3;
const MAX_MESSAGES = 40;
const STARTERS = ["How do credits work?", "How do I cancel my plan?", "Why is my match score blank?", "Does Jingalala apply to jobs for me?"];

let nextId = 0;
const id = () => `h${++nextId}`;

function SourceLinks({ sources }) {
  const linked = sources.filter((s) => s.link);
  if (!linked.length) return null;
  const cls = "inline-flex items-center gap-1 text-caption text-brand-deep underline underline-offset-4 hover:text-ink max-md:min-h-9";
  return (
    <p className="mt-2 text-caption text-muted">
      From the help text:{" "}
      {linked.map((s, i) => (
        <span key={`${s.title}-${i}`}>
          {i > 0 && " · "}
          {s.link.external
            ? <a href={s.link.to} target="_blank" rel="noopener noreferrer" className={cls}>{s.title}<ExternalLink className="w-3 h-3" aria-hidden="true" /><span className="sr-only"> (opens in a new tab)</span></a>
            : <Link to={s.link.to} className={cls}>{s.title}</Link>}
        </span>
      ))}
    </p>
  );
}

function SupportBlock({ support }) {
  if (!support) return null;
  const cls = "font-medium text-brand-deep underline underline-offset-4 hover:text-ink";
  return (
    <p className="mt-2 pt-2 border-t border-line-soft text-small text-ink-2 flex items-start gap-1.5">
      <Mail className="w-3.5 h-3.5 mt-0.5 shrink-0 text-muted" aria-hidden="true" />
      <span>
        Need a person? Email <a href={`mailto:${support.email}`} className={cls}>{support.email}</a>
        {support.link && <> or open <a href={support.link.to} target="_blank" rel="noopener noreferrer" className={cls}>Support<span className="sr-only"> (opens in a new tab)</span></a></>}.
      </span>
    </p>
  );
}

function Message({ m, onRetry }) {
  if (m.role === "user") {
    return <div className="ml-auto max-w-[85%] bg-cream-2 text-ink rounded-xl px-3 py-2 text-ui whitespace-pre-line break-words">{m.text}</div>;
  }
  return (
    <div className={cn("max-w-[92%] bg-white border rounded-xl px-3 py-2.5 text-ui text-ink", m.error ? "border-danger-deep/40" : "border-line")}>
      <p className="whitespace-pre-line break-words">{m.text}</p>
      {m.error && onRetry && (
        <button type="button" onClick={onRetry} className="mt-2 inline-flex items-center gap-1.5 text-small font-medium text-brand-deep underline underline-offset-4 hover:text-ink max-md:min-h-9">
          <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />Try again
        </button>
      )}
      {m.sources && <SourceLinks sources={m.sources} />}
      {m.support && <SupportBlock support={m.support} />}
    </div>
  );
}

export default function HelpAssistant() {
  const { mode, base } = useApp();
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState(false);
  const inputRef = useRef(null);
  const launcherRef = useRef(null);
  const endRef = useRef(null);
  const abortRef = useRef(null);
  const lastQuestion = useRef("");

  const close = useCallback(() => { setOpen(false); launcherRef.current?.focus(); }, []);
  useEffect(() => { if (open) inputRef.current?.focus(); }, [open]);
  useEffect(() => { endRef.current?.scrollIntoView?.({ block: "end" }); }, [messages, pending, open]);
  useEffect(() => () => abortRef.current?.abort(), []);

  const ask = useCallback(async (text) => {
    const q = text.trim().replace(/\s+/g, " ").slice(0, MAX_LEN);
    if (q.length < MIN_LEN || pending) return;
    lastQuestion.current = q;
    setDraft("");
    setPending(true);
    setMessages((prev) => [...prev, { id: id(), role: "user", text: q }].slice(-MAX_MESSAGES));
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const r = await helpService.ask(q, { base, signal: controller.signal });
      setMessages((prev) => [...prev, { id: id(), role: "assistant", text: r.answer, sources: r.sources, support: r.answered ? null : r.support }].slice(-MAX_MESSAGES));
    } catch (err) {
      if (controller.signal.aborted) return;
      setMessages((prev) => [...prev, { id: id(), role: "assistant", error: true, text: helpErrorText(err) }].slice(-MAX_MESSAGES));
    } finally {
      if (abortRef.current === controller) { abortRef.current = null; setPending(false); }
    }
  }, [base, pending]);

  const reset = () => { abortRef.current?.abort(); abortRef.current = null; setPending(false); setMessages([]); setDraft(""); inputRef.current?.focus(); };
  const onKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); ask(draft); }
  };

  const demo = mode === "demo";
  const canSend = draft.trim().length >= MIN_LEN && !pending;

  return (
    <div className="print:hidden">
      {open && (
        <section
          role="dialog"
          aria-label="Help assistant"
          onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } }}
          className="fixed z-[55] inset-x-3 bottom-[4.75rem] md:inset-x-auto md:right-4 md:w-[400px] flex flex-col max-h-[min(36rem,calc(100dvh-7rem))] bg-cream border border-line rounded-[20px] shadow-app overflow-hidden"
        >
          <header className="flex items-start gap-2 px-4 pt-3.5 pb-2.5 border-b border-line bg-white">
            <div className="min-w-0 flex-1">
              <h2 className="font-display text-title leading-tight text-ink">Help</h2>
              <p className="mt-0.5 text-caption text-muted leading-snug">
                {demo
                  ? "Demo: answers come from the public FAQ. No AI is used."
                  : "Answers come from Jingalala’s own help text. Don’t type passwords, card numbers or personal details. Your question is processed by an AI service."}
              </p>
            </div>
            {messages.length > 0 && (
              <button type="button" onClick={reset} aria-label="Start a new conversation" className="w-9 h-9 [@media(pointer:coarse)]:w-11 [@media(pointer:coarse)]:h-11 rounded-lg hover:bg-cream-2 flex items-center justify-center text-muted hover:text-ink">
                <RotateCcw className="w-4 h-4" aria-hidden="true" />
              </button>
            )}
            <button type="button" onClick={close} aria-label="Close help" className="w-9 h-9 [@media(pointer:coarse)]:w-11 [@media(pointer:coarse)]:h-11 rounded-lg hover:bg-cream-2 flex items-center justify-center text-muted hover:text-ink">
              <X className="w-4 h-4" aria-hidden="true" />
            </button>
          </header>

          <div role="log" aria-live="polite" aria-relevant="additions" aria-busy={pending} className="flex-1 min-h-[9rem] overflow-y-auto px-4 py-3 flex flex-col gap-2.5">
            {messages.length === 0 && (
              <div>
                <p className="text-ui text-ink-2">Ask me how Jingalala works: pricing, credits, applications, your resume, the inbox or your account.</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  {STARTERS.map((s) => (
                    <button key={s} type="button" onClick={() => ask(s)} className="rounded-lg border border-line-strong bg-white px-2.5 py-1.5 text-small text-ink-2 hover:bg-cream-2 hover:border-ink [@media(pointer:coarse)]:min-h-11">
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((m, i) => (
              <Message key={m.id} m={m} onRetry={m.error && i === messages.length - 1 ? () => ask(lastQuestion.current) : undefined} />
            ))}
            {pending && <p className="text-small text-muted" role="status">Looking that up…</p>}
            <div ref={endRef} />
          </div>

          <form onSubmit={(e) => { e.preventDefault(); ask(draft); }} className="border-t border-line bg-white p-3">
            <label htmlFor="help-input" className="sr-only">Your question</label>
            <div className="flex items-end gap-2">
              <textarea
                id="help-input"
                ref={inputRef}
                value={draft}
                onChange={(e) => setDraft(e.target.value.slice(0, MAX_LEN))}
                onKeyDown={onKeyDown}
                rows={2}
                maxLength={MAX_LEN}
                placeholder="Ask about using Jingalala"
                className="flex-1 resize-none rounded-lg border border-line-strong bg-white px-3 py-2 text-ui text-ink placeholder:text-muted hover:border-ink-2 focus:border-ink"
              />
              <button
                type="submit"
                disabled={!canSend}
                aria-label="Send question"
                className="shrink-0 h-10 w-10 [@media(pointer:coarse)]:h-11 [@media(pointer:coarse)]:w-11 rounded-lg bg-brand text-white hover:bg-brand-hover disabled:opacity-50 disabled:pointer-events-none flex items-center justify-center transition-colors"
              >
                <Send className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>
            <p className="mt-1.5 text-caption text-muted flex justify-between gap-2">
              <span>Enter to send, Shift+Enter for a new line.</span>
              {draft.length > MAX_LEN - 100 && <span className="tnum" aria-live="polite">{draft.length}/{MAX_LEN}</span>}
            </p>
          </form>
        </section>
      )}

      <button
        ref={launcherRef}
        type="button"
        onClick={() => (open ? close() : setOpen(true))}
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-label="Help"
        className="fixed z-40 bottom-4 right-4 h-11 px-4 max-sm:w-11 max-sm:px-0 max-sm:justify-center inline-flex items-center gap-2 rounded-lg bg-brand text-white text-ui font-medium shadow-app hover:bg-brand-hover transition-colors"
      >
        <LifeBuoy className="w-4 h-4" aria-hidden="true" /><span className="max-sm:sr-only">Help</span>
      </button>
    </div>
  );
}
