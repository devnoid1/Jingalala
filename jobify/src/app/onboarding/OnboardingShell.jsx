import React from "react";
import { ArrowRight, Check, ChevronLeft, ChevronsUpDown } from "lucide-react";
import { COUNTRIES } from "./fields.js";
import { cn } from "../../lib/utils.js";

/* Visual primitives of the welcome flow: warm paper background, one 400px column, a segmented progress bar on
   top and a Back / Skip / Next bar pinned to the bottom. Tokens are local to this folder on purpose. */

export const PAPER = "bg-cream";
const LINE = "border-line";

/** Small face tile that introduces each question. Decorative. */
export function Mascot() {
  return (
    <svg width="44" height="44" viewBox="0 0 44 44" aria-hidden="true" focusable="false" className="block">
      <rect width="44" height="44" rx="12" className="fill-pale" />
      <g strokeWidth="1.2" fill="none" strokeLinecap="round" className="stroke-brand-deep">
        <path d="M13.5 14.5q3-2.2 6 0" />
        <path d="M25.5 14.5q3-2.2 6 0" />
        <path d="M21 20.5q-2.2 4.5 1 6.8" />
        <path d="M15 32q7 4.5 14 0" />
      </g>
      <circle cx="16.5" cy="18.5" r="1.1" className="fill-brand-deep" />
      <circle cx="28.5" cy="18.5" r="1.1" className="fill-brand-deep" />
    </svg>
  );
}

/**
 * Segmented progress bar. `sections` = [{id, label}], `current` = index of the active one,
 * `fraction` (0..1) = how far through it. Finished sections get a check and a full bar.
 * The last segment hugs its label, like the reference design.
 */
export function ProgressBar({ sections, current, fraction, overall }) {
  return (
    <div role="progressbar" aria-label="Setup progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(overall)} className="px-5 pt-2.5">
      <div className="flex gap-1.5">
        {sections.map((s, i) => {
          const pct = i < current ? 100 : i === current ? Math.round(fraction * 100) : 0;
          const last = sections.length > 1 && i === sections.length - 1;
          return (
            <div key={s.id} className={cn("min-w-0", last ? "w-[84px] shrink-0" : "flex-1")}>
              <div className="h-[3px] rounded-full bg-line overflow-hidden">
                <div className="h-full w-full origin-left bg-ink transition-transform duration-500 ease-out motion-reduce:transition-none" style={{ transform: `scaleX(${pct / 100})` }} />
              </div>
              <div className={cn("mt-1.5 flex items-center gap-1 text-[12px] leading-none truncate", last && "justify-end", i === current ? "text-ink font-medium" : "text-muted")}>
                {i < current && <Check className="w-3 h-3 shrink-0" aria-hidden="true" />}
                <span className="truncate">{s.label}</span>
                {i < current && <span className="sr-only"> (done)</span>}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** The question: face tile, heading (focus target for screen readers), optional supporting text. */
export function Question({ title, hint, headingRef, children }) {
  return (
    <div>
      <Mascot />
      <h1 ref={headingRef} tabIndex={-1} className="mt-4 text-[20px] leading-[1.4] font-medium text-ink outline-none">{title}</h1>
      {hint && <p className="mt-2 text-[14px] leading-[1.55] text-muted">{hint}</p>}
      {children}
    </div>
  );
}

const base = "h-9 rounded-md px-4 text-[13.5px] font-medium inline-flex items-center justify-center gap-1.5 transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink";

/**
 * Bottom action bar. `onBack` hides Back when absent; `onSkip` adds a Skip; `next` = { label, disabled, busy }.
 * `wide` makes the primary button fill the column (welcome and finish). Primary is the form's submit button.
 */
export function Footer({ onBack, onSkip, next, wide, skipDisabled }) {
  return (
    <div className="fixed inset-x-0 bottom-0 px-5 pb-8 pt-6 bg-gradient-to-t from-cream from-60% to-transparent pointer-events-none">
      <div className="mx-auto w-full max-w-[400px] flex items-center justify-between gap-2 pointer-events-auto">
        {!wide && (
          <button type="button" onClick={onBack} disabled={!onBack} className={cn(base, "px-2 text-ink-2 hover:text-ink disabled:invisible")}>
            <ChevronLeft className="w-4 h-4" aria-hidden="true" />Back
          </button>
        )}
        <div className={cn("flex gap-2", wide && "w-full")}>
          {onSkip && (
            <button type="button" onClick={onSkip} disabled={skipDisabled} className={cn(base, "bg-cream-2 text-ink hover:bg-line-soft disabled:opacity-50")}>Skip</button>
          )}
          <button type="submit" disabled={next.disabled || next.busy}
            className={cn(base, "bg-brand text-white hover:bg-brand-hover active:translate-y-px disabled:bg-cream-2 disabled:text-muted disabled:cursor-not-allowed disabled:active:translate-y-0", wide && "w-full h-10")}>
            {next.busy ? "Please wait…" : next.label}<ArrowRight className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>
      </div>
    </div>
  );
}

/** Multi-line text box in the reference style, with optional suggestion chips underneath. */
export function TextCard({ value, onChange, placeholder, label, maxLength = 300, error, describedBy, rows = 5, autoFocus }) {
  return (
    <textarea aria-label={label} aria-invalid={Boolean(error)} aria-describedby={describedBy} data-autofocus={autoFocus ? "" : undefined}
      value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} maxLength={maxLength} rows={rows}
      className={cn("mt-5 w-full resize-none rounded-lg border p-3.5 text-[14px] leading-[1.5] text-ink placeholder:text-muted outline-none transition-colors", PAPER, error ? "border-danger-deep" : "border-muted")} />
  );
}

export function SuggestionChips({ items, onPick, isActive }) {
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      {items.map((x) => (
        <button key={x} type="button" onClick={() => onPick(x)} aria-pressed={isActive ? isActive(x) : undefined}
          className={cn("h-7 rounded-full border px-3 text-[12px] text-ink-2 transition-colors hover:bg-white hover:border-line-strong", LINE, isActive?.(x) ? "bg-white border-ink text-ink" : "")}>
          {x}
        </button>
      ))}
    </div>
  );
}

/** Country selector + number, one bordered control. The native <select> sits invisibly over the code for free a11y. */
export function PhoneField({ iso, national, onChange, error, onBlur, errorId }) {
  const c = COUNTRIES.find((x) => x[0] === iso) || COUNTRIES[0];
  return (
    <div className={cn("mt-5 flex h-11 rounded-lg border transition-colors focus-within:outline-2 focus-within:outline-ink focus-within:outline-offset-[3px]", PAPER, error ? "border-danger-deep" : LINE)}>
      <label className={cn("relative flex items-center gap-1 pl-3 pr-2 border-r cursor-pointer text-[13px] text-ink-2", LINE)}>
        <span aria-hidden="true" className="font-medium">{c[0]}</span>
        <ChevronsUpDown className="w-3 h-3 text-muted" aria-hidden="true" />
        <select aria-label="Country code" value={c[0]} onChange={(e) => onChange({ iso: e.target.value, national })} className="absolute inset-0 w-full opacity-0 cursor-pointer focus-visible:outline-none!">
          {COUNTRIES.map(([i, name, dial]) => <option key={i} value={i}>{name} (+{dial})</option>)}
        </select>
      </label>
      <span aria-hidden="true" className="flex items-center pl-3 text-[14px] text-ink-2">+{c[2]}</span>
      <input type="tel" inputMode="tel" autoComplete="tel-national" data-autofocus="" aria-label="WhatsApp number" aria-invalid={Boolean(error)} aria-describedby={error ? errorId : undefined}
        value={national} maxLength={16} placeholder="98765 43210"
        onChange={(e) => onChange({ iso: c[0], national: e.target.value.replace(/[^\d\s-]/g, "") })} onBlur={onBlur}
        className="min-w-0 flex-1 bg-transparent px-2 text-[14px] text-ink placeholder:text-muted outline-none focus-visible:outline-none!" />
    </div>
  );
}
