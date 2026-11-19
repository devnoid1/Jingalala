import React, { useEffect, useState } from "react";

/** Score colour: the status tokens only, so it re-skins with the app and keeps its contrast. */
export const scoreColor = (v) => (v >= 80 ? "var(--color-success)" : v >= 60 ? "var(--color-sun-deep)" : "var(--color-danger-deep)");

/** A 0-100 ring with the number inside. The ring animates in once (and not at all with reduced motion). */
export default function ScoreDial({ value, size = 76, caption, faded, label }) {
  const stroke = Math.max(5, Math.round(size / 11));
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const [shown, setShown] = useState(0);
  useEffect(() => {
    const t = requestAnimationFrame(() => setShown(value));
    return () => cancelAnimationFrame(t);
  }, [value]);
  return (
    <figure className="flex flex-col items-center gap-1 m-0" aria-label={label || `Score ${value} out of 100`}>
      <div className="relative" style={{ width: size, height: size }}>
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="-rotate-90" aria-hidden="true">
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--color-line)" strokeWidth={stroke} />
          <circle
            cx={size / 2} cy={size / 2} r={r} fill="none" stroke={faded ? "var(--color-faint)" : scoreColor(value)} strokeWidth={stroke} strokeLinecap="round"
            strokeDasharray={c} strokeDashoffset={c * (1 - shown / 100)}
            className="transition-[stroke-dashoffset] duration-700 ease-out motion-reduce:transition-none"
          />
        </svg>
        <span className="absolute inset-0 flex items-center justify-center font-semibold tabular-nums" style={{ fontSize: size * 0.28 }}>{value}</span>
      </div>
      {caption && <figcaption className="text-[12px] text-muted">{caption}</figcaption>}
    </figure>
  );
}
