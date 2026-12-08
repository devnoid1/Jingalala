import React from "react";

/**
 * One real capture of the /demo workspace, in two shapes: the desktop pane (1208 x 790) and, below 640 px, a real phone
 * layout of the same screen (360 px wide at 2x, public/assets/product/<name>-m.webp) so its text stays readable instead of
 * a desktop screenshot shrunk to a postage stamp. Both are unedited captures; re-shoot them whenever the app UI changes
 * (shots tooling: docs/design-system/README.md section 10). A phone variant is optional: without one, the desktop image is used.
 *
 * The <img> carries the DESKTOP size, but a phone loads the other file. `--ar` / `--ar-m` hand both proportions to the CSS
 * (styles/public.css), so a lazy image reserves the right height before it loads and the page below it does not move.
 */
export default function ProductShot({ name, size, phone, alt, priority = false, eager = false }) {
  const [w, h] = size;
  return (
    <picture>
      {phone && <source media="(max-width: 639px)" srcSet={`/assets/product/${name}-m.webp`} width={phone[0]} height={phone[1]} />}
      <img
        src={`/assets/product/${name}.webp`} width={w} height={h} alt={alt}
        loading={priority || eager ? "eager" : "lazy"} decoding="async" fetchPriority={priority ? "high" : undefined}
        style={{ "--ar": `${w} / ${h}`, "--ar-m": phone ? `${phone[0]} / ${phone[1]}` : `${w} / ${h}` }}
      />
    </picture>
  );
}
