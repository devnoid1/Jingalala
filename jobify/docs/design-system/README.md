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
  src/components/                  public site sections and pages
  src/app/                         signed-in app and demo workspace (same tokens)
  docs/design-system/README.md     this file
```

### Not part of the system

`src/app/ResumeDocument.jsx` (the printable résumé) and `src/mocks/` are deliberately left neutral: a résumé must stay
print-safe, and mock data is not UI.

---

## 11. Known differences from the reference

- **Display face:** the reference uses a licensed serif that is wider than any free equivalent. Newsreader is the closest free
  face with the same character. If you license the original, change `--font-display` in `@theme` and nothing else.
- **Button contrast:** white on `#FF6106` is 3.0 : 1 (section 2), matching the reference.
- **Imagery:** the reference's illustrations and product photography are not reproduced. Pastel geometry stands in for them.
