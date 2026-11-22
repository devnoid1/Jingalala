import React, { useEffect, useRef, useState } from "react";
import { X, ChevronLeft, ChevronRight, Check, AlertCircle, Inbox, MoreHorizontal } from "lucide-react";
import { cn } from "../lib/utils.js";
import { useApp } from "./AppProvider.jsx";

/* Shared dashboard primitives. Tokens: styles/globals.css (:root), re-pointed for the app by styles/app.css (.app). */

export function Button({ variant = "primary", size = "md", className, type = "button", ...p }) {
  const v = {
    primary: "bg-brand text-white hover:bg-brand-hover disabled:bg-cream-2 disabled:text-muted disabled:opacity-100",
    outline: "bg-white text-ink border border-line-strong hover:bg-cream-2 hover:border-ink",
    ghost: "text-ink-2 hover:bg-cream-2 hover:text-ink",
    danger: "bg-danger-deep text-white hover:opacity-90",
  }[variant];
  // 44px on touch screens, compact on pointer devices (WCAG 2.2 target size).
  const s = { sm: "h-8 px-3 text-small", md: "h-9 px-4 text-small", lg: "h-11 px-5 text-ui" }[size] + " [@media(pointer:coarse)]:min-h-11";
  return (
    <button
      type={type}
      className={cn("inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition-colors disabled:opacity-50 disabled:pointer-events-none active:translate-y-px", v, s, className)}
      {...p}
    />
  );
}

export function Badge({ tone = "neutral", className, children }) {
  const t = {
    neutral: "bg-cream-2 text-ink-2",
    success: "bg-success-soft text-success-deep",
    warning: "bg-warning-soft text-warning-deep",
    info: "bg-info-soft text-info-deep",
    danger: "bg-danger-soft text-danger-deep",
  }[tone];
  return <span className={cn("inline-flex items-center rounded-full px-2 py-0.5 text-caption font-medium whitespace-nowrap", t, className)}>{children}</span>;
}

// Letter-avatar tints: six quiet pairs from the Paper & Moss palette (letter contrast 8.6 to 12.2 : 1), so a list of companies
// is told apart by tint and initial without a rainbow competing with the one moss accent. The tint comes from a stable hash of
// `seed` (the company name), never from data, so a company keeps its tile everywhere it appears.
const TONES = [
  ["--color-brand-tint", "--color-brand-deep"],
  ["--color-pale", "--color-forest"],
  ["--color-cream-2", "--color-ink-2"],
  ["--color-forest-100", "--color-forest"],
  ["--color-leaf-soft", "--color-brand-deep"],
  ["--color-line", "--color-ink"],
];
const toneFor = (seed) => TONES[[...String(seed)].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7) % TONES.length];

export function Avatar({ label, seed, size = 32, square, className, src }) {
  // Optional image (e.g. a scraped company logo). A missing or broken image falls back to the label.
  const [broken, setBroken] = useState(false);
  const showImage = Boolean(src) && !broken;
  const [bg, fg] = seed ? toneFor(seed) : ["--color-line", "--color-ink-2"];
  return (
    <span
      aria-hidden="true"
      style={{ width: size, height: size, background: `var(${showImage ? "--color-paper" : bg})`, color: `var(${fg})`, fontSize: size * 0.38 }}
      className={cn("shrink-0 inline-flex items-center justify-center font-semibold", square ? "rounded-lg" : "rounded-full",
        showImage ? "overflow-hidden border border-line" : seed && "ring-1 ring-inset ring-ink/10", className)}
    >
      {showImage ? (
        <img src={src} alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer"
             onError={() => setBroken(true)} className="w-full h-full object-contain p-1" />
      ) : label}
    </span>
  );
}

export const initialsOf = (s = "") => s.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();

export function Field({ label, hint, error, children, className, htmlFor }) {
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      {label && (
        <label htmlFor={htmlFor} className="text-caption text-ink-2 font-medium">
          {label}
        </label>
      )}
      {children}
      {error ? (
        <p role="alert" className="text-caption text-danger-deep">{error}</p>
      ) : hint ? (
        <p className="text-caption text-muted">{hint}</p>
      ) : null}
    </div>
  );
}

export const inputCls =
  "w-full h-10 rounded-lg border border-faint bg-white px-3 text-ui text-ink placeholder:text-muted hover:border-ink-2 focus:border-ink aria-[invalid=true]:border-danger-deep";

export const Input = React.forwardRef(({ className, ...p }, ref) => <input ref={ref} className={cn(inputCls, className)} {...p} />);
export const Textarea = ({ className, ...p }) => <textarea className={cn(inputCls, "h-auto py-2 min-h-[88px] resize-y", className)} {...p} />;
const CHEVRON = `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%235F655B' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E")`;
export const Select = ({ className, children, style, ...p }) => (
  <select
    style={{ backgroundImage: CHEVRON, backgroundRepeat: "no-repeat", backgroundPosition: "right 10px center", ...style }}
    className={cn(inputCls, "appearance-none pr-8 cursor-pointer", className)}
    {...p}>
    {children}
  </select>
);

/** Accessible modal dialog / side drawer: Escape closes, focus is trapped and restored. */
export function Dialog({ open, onClose, title, children, footer, side, width = 480 }) {
  const ref = useRef(null);
  // Callers pass inline onClose (a new function every render). Read it through a ref so the
  // effect below runs only when `open` changes; otherwise each keystroke re-ran it, moved
  // focus to the first focusable (the Close button) and the next space closed the dialog.
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement;
    const el = ref.current;
    (el?.querySelector("input,select,textarea") || el?.querySelector("button,[tabindex]"))?.focus();
    const onKey = (e) => {
      if (e.key === "Escape") onCloseRef.current();
      if (e.key === "Tab" && el) {
        const f = [...el.querySelectorAll("a[href],button:not([disabled]),input,select,textarea,[tabindex]:not([tabindex='-1'])")];
        if (!f.length) return;
        const first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); prev?.focus?.(); };
  }, [open]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-[70] flex" style={{ justifyContent: side ? "flex-end" : "center", alignItems: side ? "stretch" : "center" }}>
      <div className="absolute inset-0 bg-ink/40" onClick={onClose} aria-hidden="true" />
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        style={{ width: `min(${width}px, 100%)` }}
        className={cn("relative bg-white shadow-xl flex flex-col max-h-full", side ? "h-full border-l border-line" : "rounded-2xl max-h-[90vh] mx-4 border border-line")}
      >
        <div className="flex items-center justify-between px-5 h-14 border-b border-line shrink-0">
          <h2 className="font-display text-lead">{title}</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="w-9 h-9 rounded-lg hover:bg-cream-2 flex items-center justify-center">
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="p-5 overflow-y-auto flex-1">{children}</div>
        {footer && <div className="px-5 py-3 border-t border-line flex justify-end gap-2 shrink-0">{footer}</div>}
      </div>
    </div>
  );
}

export function ConfirmDialog({ open, title, message, confirmLabel = "Delete", onConfirm, onClose }) {
  return (
    <Dialog open={open} onClose={onClose} title={title} width={400}
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button variant="danger" onClick={onConfirm}>{confirmLabel}</Button></>}>
      <p className="text-ui text-muted">{message}</p>
    </Dialog>
  );
}

// First, last and the pages around the current one; null marks a gap ("…").
// Rendering every page broke the layout with real data (198 pages on Founders).
function pageWindow(page, pages) {
  if (pages <= 7) return Array.from({ length: pages }, (_, i) => i + 1);
  const keep = new Set([1, pages, page - 1, page, page + 1].filter((n) => n >= 1 && n <= pages));
  const out = [];
  [...keep].sort((a, b) => a - b).forEach((n, i, arr) => {
    if (i > 0 && n - arr[i - 1] > 1) out.push(null);
    out.push(n);
  });
  return out;
}

export function Pagination({ page, total, pageSize, onChange }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (pages <= 1) return null;
  const btn = "w-8 h-8 rounded-lg flex items-center justify-center text-small hover:bg-line-soft disabled:opacity-40 disabled:pointer-events-none";
  return (
    <nav aria-label="Pagination" className="flex items-center gap-1">
      <button type="button" aria-label="Previous page" className={btn} disabled={page === 1} onClick={() => onChange(page - 1)}><ChevronLeft className="w-4 h-4" /></button>
      {pageWindow(page, pages).map((n, i) =>
        n === null ? (
          <span key={`gap-${i}`} className="w-8 h-8 flex items-center justify-center text-small text-faint" aria-hidden="true">…</span>
        ) : (
          <button key={n} type="button" aria-current={n === page ? "page" : undefined} onClick={() => onChange(n)}
            className={cn(btn, n === page && "bg-brand text-white hover:bg-brand")}>{n}</button>
        ))}
      <button type="button" aria-label="Next page" className={btn} disabled={page === pages} onClick={() => onChange(page + 1)}><ChevronRight className="w-4 h-4" /></button>
    </nav>
  );
}

export function EmptyState({ icon: Icon = Inbox, title, text, action }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-14 px-6 gap-2">
      <span className="w-11 h-11 rounded-lg bg-white border border-line flex items-center justify-center mb-1"><Icon className="w-5 h-5 text-ink-2" aria-hidden="true" /></span>
      <p className="font-display text-lead">{title}</p>
      {text && <p className="text-small text-muted max-w-sm leading-relaxed">{text}</p>}
      {action}
    </div>
  );
}

export const Skeleton = ({ className }) => <div className={cn("animate-pulse rounded-md bg-line-soft", className)} aria-hidden="true" />;

export function PageHeader({ icon: Icon, title, children, sub }) {
  return (
    <div className="min-h-[56px] border-b border-line bg-white px-4 md:px-6 py-2 flex flex-wrap items-center gap-x-3 gap-y-2">
      {Icon && <Icon className="w-4 h-4 text-ink-2" aria-hidden="true" />}
      <h1 className="font-display text-lead">{title}</h1>
      {sub}
      <div className="ml-auto max-sm:ml-0 max-sm:w-full flex flex-wrap items-center gap-2">{children}</div>
    </div>
  );
}

/**
 * A "More" button with a small menu for secondary actions, so a crowded header keeps one clear primary action.
 * Keyboard: opens with Enter/Space, focus moves to the first item, arrows move, Escape closes and returns focus, a click outside closes.
 * Items are <MenuItem>; choosing one closes the menu.
 */
export function MoreMenu({ label = "More", children }) {
  const [open, setOpen] = useState(false);
  const root = useRef(null);
  const btn = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    root.current?.querySelector('[role="menuitem"]')?.focus();
    const onKey = (e) => {
      if (e.key === "Escape") { setOpen(false); btn.current?.focus(); return; }
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      const items = [...root.current.querySelectorAll('[role="menuitem"]:not([disabled])')];
      const i = items.indexOf(document.activeElement);
      e.preventDefault();
      items[(i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length]?.focus();
    };
    const onDown = (e) => { if (!root.current?.contains(e.target)) setOpen(false); };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onDown);
    return () => { document.removeEventListener("keydown", onKey); document.removeEventListener("mousedown", onDown); };
  }, [open]);
  return (
    <div ref={root} className="relative">
      <Button ref={btn} variant="outline" aria-haspopup="menu" aria-expanded={open} aria-label={label} onClick={() => setOpen(!open)}>
        <MoreHorizontal className="w-4 h-4" aria-hidden="true" /><span className="max-sm:sr-only">{label}</span>
      </Button>
      {open && <div role="menu" aria-label={label} onClick={() => setOpen(false)} className="absolute right-0 top-full mt-1 z-30 min-w-[240px] max-w-[calc(100vw-32px)] rounded-xl border border-line bg-white shadow-lg py-1">{children}</div>}
    </div>
  );
}
export function MenuItem({ icon: Icon, children, sub, className, ...p }) {
  return (
    <button type="button" role="menuitem" className={cn("flex w-full items-center gap-2.5 px-3 min-h-10 py-1.5 text-small text-left hover:bg-cream-2 focus-visible:bg-cream-2 disabled:opacity-50", className)} {...p}>
      {Icon && <Icon className="w-4 h-4 shrink-0 text-ink-2" aria-hidden="true" />}
      <span className="min-w-0"><span className="block">{children}</span>{sub && <span className="block truncate text-caption text-muted">{sub}</span>}</span>
    </button>
  );
}

export function DemoNotice({ children }) {
  return <p className="text-caption text-muted">{children}</p>;
}

export function ToastViewport() {
  const { toasts, dismissToast } = useApp();
  return (
    <div className="fixed bottom-[4.75rem] right-4 z-[90] flex flex-col gap-2" role="status" aria-live="polite">   {/* above the help launcher */}
      {toasts.map((t) => (
        <div key={t.id} className="on-dark flex items-center gap-2 bg-forest text-white text-small rounded-lg pl-3 pr-2 py-2.5 shadow-lg max-w-sm">
          {t.tone === "error" ? <AlertCircle className="w-4 h-4 text-danger-soft" /> : <Check className="w-4 h-4 text-brand-200" />}
          <span className="flex-1">{t.message}</span>
          <button type="button" aria-label="Dismiss" onClick={() => dismissToast(t.id)} className="w-8 h-8 rounded hover:bg-white/10 flex items-center justify-center"><X className="w-3.5 h-3.5" /></button>
        </div>
      ))}
    </div>
  );
}

/**
 * A banner for a state the whole screen needs to know about: demo data, out of credits, a failed load. One shape for
 * every tone so warnings never look like decoration. `role="status"` (polite) unless `tone="danger"` (assertive alert).
 */
export function Notice({ tone = "info", className, children }) {
  const t = {
    info: "bg-info-soft text-info-deep",
    warning: "bg-warning-soft text-warning-deep",
    danger: "bg-danger-soft text-danger-deep",
    success: "bg-success-soft text-success-deep",
  }[tone];
  return <div role={tone === "danger" ? "alert" : "status"} className={cn("text-small px-4 py-2 text-center", t, className)}>{children}</div>;
}
