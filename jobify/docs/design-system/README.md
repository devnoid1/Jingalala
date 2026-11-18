# Jingalala Design System

The visual language of [jingalala.work](https://jingalala.work): colour, type, spacing, components and the rules for
extending them. It is modelled on the look of [pangram.com](https://www.pangram.com/): warm cream paper, near-black ink,
deep forest-green bands, **one** hot orange for action, pastel highlights, and a refined serif for headings.

> **Scope.** This system changes how Jingalala *looks*. It never changes what the site *says or does*: copy, prices,
> policies, features and information architecture are defined elsewhere (`src/data/`) and are untouched by design work.

---

## 1. Principles

1. **One action colour.** Orange (`brand`) means "do this". If something is orange and not clickable, it is wrong.
2. **Warm, not white.** Pages sit on cream; white is reserved for cards that lift off it.
3. **Serif for voice, sans for work.** Headings are serif; everything you read, click or type is sans.
4. **Dark is a band, not a mode.** Forest green appears as full-width bands and raised panels (How it works, call to action,
   footer). There is no dark theme.
5. **Pastels are punctuation.** Pink, sky and yellow label things (tag chips) and decorate corners. They never carry meaning alone.
6. **Tokens, never hex.** Components use token class names (`bg-cream`, `text-ink`). A raw `#hex` in a component is a bug.

---

## 2. Colour

All colours are defined once, in `src/styles/globals.css` inside `@theme`. Tailwind turns each into utilities
(`bg-*`, `text-*`, `border-*`, `ring-*`, `from-*` ...), so `--color-cream` becomes `bg-cream`.

### Surfaces

| Token | Hex | Use |
|---|---|---|
| `cream` | `#F8F7F6` | Page background, every section |
| `cream-2` | `#F1EFEC` | Inputs, chips, hover fills, sidebar highlights |
| `paper` / `white` | `#FFFFFF` | Cards that sit on cream, the floating navigation |

### Ink (text)

| Token | Hex | Use | Contrast on cream / white |
|---|---|---|---|
| `ink` | `#090A0B` | Headings, primary text | 18.5 : 1 |
| `ink-2` | `#3F4A55` | Body copy, labels | 8.5 : 1 |
| `muted` | `#5A6772` | Secondary text, captions, hints | 5.4 : 1 / 5.8 : 1 (5.1 : 1 on `cream-2`) |
| `faint` | `#919EAB` | Placeholders, disabled, decorative only | 2.6 : 1, **never for real text** |

### Hairlines

| Token | Hex | Use |
|---|---|---|
| `line` | `#E6E3DE` | Card and input borders |
| `line-soft` | `#EDEAE5` | Dividers inside a card |
| `line-strong` | `#D5D1CB` | Dotted patterns, scrollbar thumb |

### Brand

| Token | Hex | Use |
|---|---|---|
| `brand` | `#FF6106` | Primary buttons, active toggles, the logo mark, the tag chip corner |
| `brand-hover` | `#CC4A00` | Hover state of a brand button |
| `brand-deep` | `#9A3412` | Orange used **as text** on cream (column headings, small caps). 6.8 : 1 |
| `brand-tint` | `#FEC3B0` | Selection highlight, soft secondary fills, tag chip (peach) |

**Text on a brand button is white** (`bg-brand text-white`, medium weight). White on `#FF6106` is 3.0 : 1, which passes AA only for large text (18.66 px bold or 24 px), so keep these buttons at their current size or larger and never use white-on-orange for body text. The hover colour `brand-hover` (`#CC4A00`) is a deeper orange that reaches 4.6 : 1 with white. If a stricter AA pass is required, darken `brand` for buttons only (for example `#C84700`, 4.8 : 1).

### Shades (hierarchy)

Use the base token for the default, a lighter step for a soft fill, a deeper step for text on that fill. Every pair below was
measured; do not mix pairs that are not listed.

| Family | Tokens | Use | Verified pair (contrast) |
|---|---|---|---|
| **Brand scale** | `brand-50 #FFF4ED`, `100 #FFE6D5`, `200 #FFCBAA`, `300 #FFA66E`, `400 #FF8433`, `500 #FF6106` (= `brand`), `600 #E85A00`, `700 #CC4A00` (= `brand-hover`), `800 #9A3412` (= `brand-deep`), `900 #7C2D12` | 50 to 200: soft fills and borders (secondary button, hover). 300 to 400: accents on dark. 700: pressed / hover **background**. 800 to 900: orange as **text** | `brand-800` on `brand-50` 6.8 : 1; `brand-900` on `brand-100` 7.8 : 1; white on `brand-700` 4.6 : 1; `brand-300` on `forest-3` 9.0 : 1 |
| **Forest tints** | `forest-50 #ECF4F2`, `100 #D3E6E1`, `200 #A6CDC4`, `300 #6FAEA0`, `400 #338B7A` | Light surfaces that belong to the dark family | `forest` on `forest-50` 13.7 : 1; `forest` on `forest-100` 11.8 : 1 |
| **Sky** | `sky` (chip / shape), `sky-soft #E6F3FD`, `sky-deep #1D5F8F` | Informational chips | `sky-deep` on `sky-soft` 6.0 : 1 |
| **Sun** | `sun`, `sun-soft #FFF6CF`, `sun-deep #7A5B00` | Highlights, warnings | `sun-deep` on `sun-soft` 5.8 : 1 |
| **Lilac** | `lilac`, `lilac-soft #FAE8FF`, `lilac-deep #7A2A8A` | Tags, "Review" badge | `lilac-deep` on `lilac-soft` 7.2 : 1 |
| **Status** | `success-soft/-deep`, `warning-soft/-deep`, `danger-soft/-deep`, `info-soft/-deep` | `Badge` tones (`src/app/ui.jsx`), hero status badges | 5.8 / 6.0 / 5.6 / 4.9 : 1 |

Rules of thumb: **never** put `brand-700` or lighter orange as text on cream (4.3 : 1 or lower); use `brand-800`. Use
the numbered brand steps and the `-soft` / `-deep` pairs; never invent an in-between hex.

### Forest (dark bands)

| Token | Hex | Use |
|---|---|---|
| `forest` | `#002B24` | Footer band, call-to-action card, dark panels, the "BEST VALUE" banner |
| `forest-2` | `#004038` | Raised surface on a forest band |
| `forest-3` | `#001F1A` | Deepest band background (How it works) |
| `forest-4` | `#083428` | Reserved for a third level of depth |

On forest use `cream` (14.3 : 1), `sun` (12.4 : 1) for a highlighted heading, `white/70` for body, `brand-tint` for small labels.

### Pastels and status

| Token | Hex | Use |
|---|---|---|
| `lilac` | `#F4BEFF` | Tag chip (default), hero tag |
| `sky` | `#AAD8F9` | Tag chip, decorative triangles |
| `sun` | `#FFE782` | Tag chip, decorative triangles, headline on forest |
| `success` | `#118D57` | Positive status |

Functional colours inside the app (error red, warning amber, info blue) keep their own values: they carry meaning and are not
part of the brand palette.

---

## 3. Typography

Loaded from Google Fonts in `index.html`; defined in `@theme` as `--font-display`, `--font-sans`, `--font-mono`.

| Role | Family | Notes |
|---|---|---|
| Display (headings, prices, plan names, wordmark) | **Newsreader** | Weight 400, optical sizing on. The closest free match to the reference's warm, high-contrast serif |
| Body and UI | **Inter** | 400 / 500 / 600 |
| Data, small technical labels | **IBM Plex Mono** | Only for price footnotes such as "First week, then $5/Mo" |

### Classes

| Class | Size (fluid) | Use |
|---|---|---|
| `font-display text-hero-h1` | 44 to 72 px | Home hero only |
| `font-display text-section-h2` | 36 to 56 px | Section and page headings |
| `font-display text-card-h3` | 22 to 28 px | Card titles |
| `font-body` | 14 to 17 px | Everything else |

Rules: headings are weight 400 (the class wins over stray `font-bold`); tracking is `-0.02em` on display; body measure stays
under 75 characters; the display face is never used below 18 px.

---

## 4. Shape, depth, spacing

| Thing | Value |
|---|---|
| Button radius | `10px` (`rounded-[10px]`), rectangles, not pills |
| Card radius | `20px`; feature and CTA cards `24 to 28px` |
| Chip radius | `3px` (square on purpose) |
| Pills | Only status badges, toggles and avatars |
| Section rhythm | `py-16 md:py-24`; content max width `1120 to 1240px`; gutters `px-5 sm:px-8` |
| Shadows | Warm and soft: `shadow-subtle` (cards), `shadow-app` (floating panels), `shadow-card-hover` |
| Signature corner | `card-corner-tr` / `card-corner-bl` give one large 56 px corner |

Space more above a heading than below it; keep related items tight and separate groups generously.

---

## 5. Components

| Component | File | What defines it |
|---|---|---|
| **Primary button** | classes on `Link`/`button` | `bg-brand text-white hover:bg-brand-hover rounded-[10px] font-medium`, 44 to 48 px tall |
| **Secondary button** | same | `bg-cream-2` or `bg-white border border-line`, ink text |
| **Dashboard buttons** | `src/app/ui.jsx` | `Button` primary / outline / ghost / danger |
| **Tag chip** | `.tag-chip` in `globals.css` | Pastel rectangle, uppercase 11 px, tiny orange mark on its top-left corner. Variants `tag-lilac` (default) `tag-sky` `tag-sun` `tag-peach` |
| **Floating navigation** | `components/Navbar.jsx` | White rounded card with hairline border, 12 px from the top edge, orange "Get Started" |
| **Logo** | `components/Logo.jsx` | Orange rounded mark with a forest glyph, serif wordmark, orange full stop |
| **Forest band** | `HowItWorks.jsx` | `bg-forest-3` with `pattern-grid-forest`; cream heading, `white/70` body |
| **Call-to-action card** | `FinalCTA.jsx` | `bg-forest`, `sun` heading, two pastel corner triangles |
| **Footer** | `components/Footer.jsx` | Forest band holding a cream card; orange column headings; pastel triangles top right |
| **Plan card** | `components/Pricing.jsx` | White card, grey switch bar, dark "BEST VALUE" banner, mono intro-price line, orange CTA on the featured plan |
| **Decorative shapes** | `.shape-tri-sky`, `.shape-tri-sun`, `.shape-sq-brand` | `aria-hidden`, never carry meaning |

---

## 6. Responsive behaviour

Mobile first, tested at 390 px, 768 px, 1280 px and 1440 px.

- Navigation: floating card on every size; below `md` the links move into a rounded drawer under the card.
- Pricing cards: side by side from `md`, stacked below; the banner spacer that aligns the two cards is hidden when stacked.
- Footer card: link columns collapse to two across, then one.
- Decorative triangles on the hero are hidden below `lg`; the footer triangles scale down.
- Type is fluid (`clamp`), so no heading needs a breakpoint override.

---

## 7. Motion and states

- Sections reveal with one gentle fade-up (`reveal-init` / `reveal-active`), disabled for `prefers-reduced-motion`.
- Hover: colour changes only (`brand` to `brand-hover`, ink to a stronger ink); no scale beyond `active:scale-[0.98]`.
- **Focus ring: 2 px `brand`, 3 px offset**, visible on cream, white and forest.
- Browser surfaces are themed too: text selection (`brand-tint`), caret (`brand`), scrollbars (`line-strong` on `cream`).

---

## 8. Accessibility

- Body text is at least 4.5 : 1 everywhere (see the contrast columns above); large text at least 3 : 1.
- `faint` is decorative only. Placeholders use it because the label above them carries the meaning.
- Colour never carries meaning alone: plan state, status badges and errors also have text or icons.
- Every interactive element has a visible focus state and a hit area of at least 40 px on touch layouts.

---

## 9. Do and don't

| Do | Don't |
|---|---|
| `bg-cream`, `text-ink`, `border-line` | `bg-[#F8F7F6]`, `text-[#090A0B]` |
| One orange button per view | Two competing orange buttons |
| White text on orange buttons, nowhere else | White text on orange for small body copy |
| Pastel chip above a heading | Pastel fills as body backgrounds |
| Serif for headings and prices | Serif for UI labels or below 18 px |
| Extend `@theme` first, then use the new token | Add a one-off colour in a component |

---

## 10. Extending the system

1. Add the token to `@theme` in `src/styles/globals.css`.
2. Use it through its utility name (`bg-yourtoken`).
3. Document it in the tables above, with its contrast on the surfaces it will sit on.
4. Run `npm run check` (types, build, pre-render and the compliance checker) and look at the page at 390 px and 1440 px.

### File map

```
jobify/
  index.html                       fonts, page shell (bg-cream)
  src/styles/globals.css           @theme tokens, type classes, tag chip, shapes, shadows, focus, scrollbars
  src/components/                  public site sections and pages (Photo.jsx, Audiences.jsx, MobileCta.jsx ...)
  src/data/images.js               photo registry (size, alt, credit)
  public/assets/images/            self-hosted photos; public/ also holds the favicon, icons, manifest and og-image.png
  src/app/                         signed-in app and demo workspace (same tokens)
  docs/design-system/README.md     this file
```

### Not part of the system

`src/app/ResumeDocument.jsx` (the printable résumé) and `src/mocks/` are deliberately left neutral: a résumé must stay
print-safe, and mock data is not UI.

---

## 11. Imagery

- **Source:** Pexels only (free for commercial use, attribution not required). Files are **self-hosted** in
  `public/assets/images/<name>-<width>.jpg` (640 / 960 / 1440 px) and registered in `src/data/images.js` with intrinsic size, alt
  text and credit. Never hotlink, and never add Pinterest images (not licensed for reuse).
- **Component:** `src/components/Photo.jsx`: responsive `srcSet` + `sizes`, intrinsic `width`/`height` (no layout shift), lazy loading,
  `decoding="async"`, `priority` only for an above-the-fold image, soft fallback if the file fails.
- **Content:** product context only (desks, laptops, planners, study spaces). A stock person is **never** shown as a customer,
  quoted, or named; photos carry no testimonials. Content photos get real alt text; ornamental ones are `decorative`.
- **Shape:** 14 px radius inside a white card (audience cards), 22 to 28 px for a full-width band; one crop per image via
  `position`. Hover zoom is `motion-safe` only.
- **Brand assets** are generated, not stock: `public/favicon.svg`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png`,
  `manifest.webmanifest` and the 1200 x 630 social card `og-image.png`.

Credits: `desk-notebook`, `desk-planner` and `students-library` are Pexels photos (links in `src/data/images.js`).

---

## 12. Conversion and marketing rules

These raise clicks and sign-ups **without** touching the rules of Dodo Payments, Cashfree or Razorpay.

| Do | Why it is safe | Don't |
|---|---|---|
| State the price and renewal next to every call to action ("First week $2, then $5/month", hero line, mobile bar) | Gateways require clear price and billing disclosure before checkout | Hide terms behind the click |
| Repeat "All payments are final and non-refundable" near purchase buttons | Pre-purchase disclosure of the refund policy | Use "risk free", "money back", "guarantee" |
| Send visitors into the no-sign-up demo (`/demo/...`) from cards and buttons | Shows the product instead of promising it; the only "free" thing is a demo with sample data | Offer a free plan or free trial |
| Audience cards describe what the product does for that search | Factual, verifiable from the product | Promise interviews, offers or outcomes |
| FAQ rich results (`FAQPage` JSON-LD) built from the visible FAQ text | Structured data must match visible content | Mark up content that is not on the page |
| Social card, favicon, manifest, per-page title / description / canonical | Better click-through from search and shares | Reuse one title everywhere |
| Mobile sticky bar that steps aside near the footer | Never covers policy links or contact details | Fake urgency, countdowns, "only N left" |

Forbidden on every public page (enforced by `npm run compliance`): invented reviews, "trusted by", user counts, "#1", "award winning",
third-party logos that imply customers, free-plan wording, refund promises, test-mode wording.

---

## 13. Pitfalls handled

| Pitfall | How it is handled |
|---|---|
| Images cause layout shift | Intrinsic `width`/`height` on every `<img>` and a cream placeholder; checked by the compliance script |
| Large photos slow the page (SEO, bounce) | Three widths with `srcSet`/`sizes`, lazy below the fold, only the About band loads eagerly |
| Hotlinked images break or leak visitor data | Everything is self-hosted; the checker fails on any `http(s)` image source |
| Licence ambiguity | One source (Pexels), credits in the registry; Pinterest and unlicensed images are banned |
| Stock people read as testimonials | Alt text describes the scene; no names, quotes or "our users" captions |
| A sticky bar covers content or the footer | Shown only after the first screen, hidden near the end of the page, `inert` while hidden, off on `md` and up |
| Motion sickness | Reveal, hover zoom and the bar's slide are all `motion-safe`/reduced-motion aware |
| Shade sprawl | Only listed tokens exist; pairs are measured; `brand-700` is background-only |
| Structured data drift | `FAQPage` is generated from the same text the page renders |
| Misleading price claims | Percent off, struck-through prices and "BEST VALUE" are derived from `plans.js`, never typed |

---

## 14. Known differences from the reference

- **Display face:** the reference uses a licensed serif that is wider than any free equivalent. Newsreader is the closest free
  face with the same character. If you license the original, change `--font-display` in `@theme` and nothing else.
- **Button contrast:** white on `#FF6106` is 3.0 : 1 (section 2), matching the reference.
- **Imagery:** the reference's illustrations and product photography are not reproduced. Pastel geometry stands in for them.
