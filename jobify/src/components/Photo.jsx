import React, { useState } from "react";
import { PHOTOS } from "../data/images.js";
import { cn } from "../lib/utils.js";

/**
 * A self-hosted photo from data/images.js.
 *  - Responsive: srcSet over the available widths plus a `sizes` hint, so phones download the small file.
 *  - No layout shift: width/height attributes (intrinsic) and a cream placeholder behind the image.
 *  - Fast: lazy and async-decoded unless `priority` (use only for an above-the-fold image).
 *  - Fails soft: if the file cannot load, the placeholder stays and nothing breaks.
 *  - Accessible: pass `decorative` (or an empty alt) for ornamental use; otherwise the registry alt text is used.
 * The wrapper owns the shape (aspect ratio, radius); the image always covers it.
 */
export default function Photo({ name, sizes = "(min-width: 768px) 33vw, 100vw", decorative = false, priority = false, position = "center", className, imgClassName }) {
  const meta = PHOTOS[name];
  const [failed, setFailed] = useState(false);
  if (!meta) return null;
  const file = (w) => `/assets/images/${name}-${w}.jpg`;
  const fallbackWidth = meta.widths.includes(960) ? 960 : meta.widths[meta.widths.length - 1];

  return (
    <div className={cn("relative overflow-hidden bg-cream-2", className)}>
      {!failed && (
        <img
          src={file(fallbackWidth)}
          srcSet={meta.widths.map((w) => `${file(w)} ${w}w`).join(", ")}
          sizes={sizes}
          width={meta.width}
          height={meta.height}
          alt={decorative ? "" : meta.alt}
          aria-hidden={decorative ? "true" : undefined}
          loading={priority ? "eager" : "lazy"}
          fetchPriority={priority ? "high" : "auto"}
          decoding="async"
          onError={() => setFailed(true)}
          style={{ objectPosition: position }}
          className={cn("absolute inset-0 h-full w-full object-cover", imgClassName)}
        />
      )}
    </div>
  );
}
