import React, { useEffect, useRef, useState } from "react";
import { MoreHorizontal } from "lucide-react";
import { Button } from "./ui.jsx";
import { cn } from "../lib/utils.js";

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
    <button type="button" role="menuitem" className={cn("flex w-full items-center gap-2.5 px-3 min-h-10 max-md:min-h-11 py-1.5 text-small text-left hover:bg-cream-2 focus-visible:bg-cream-2 disabled:opacity-50", className)} {...p}>
    <button type="button" role="menuitem" className={cn("flex w-full items-center gap-2.5 px-3 min-h-10 py-1.5 text-small text-left hover:bg-cream-2 focus-visible:bg-cream-2 disabled:opacity-50", className)} {...p}>
      {Icon && <Icon className="w-4 h-4 shrink-0 text-ink-2" aria-hidden="true" />}
      <span className="min-w-0"><span className="block">{children}</span>{sub && <span className="block truncate text-caption text-muted">{sub}</span>}</span>
    </button>
  );
}
