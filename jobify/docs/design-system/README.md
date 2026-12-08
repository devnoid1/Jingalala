# Jingalala Design System

The visual language of [jingalala.work](https://jingalala.work), **one system** for the marketing site, the policy pages and the
signed-in product: colour, type, spacing, shape, components and the rules for extending them. Direction name: **Paper & Moss**.

> **Scope.** This system changes how Jingalala *looks*. It never changes what the site *says or does*. Copy, prices, plans,
> policies, business identity, SEO metadata and the compliance checks live in `src/data/` and `scripts/check-compliance.mjs` and
> are untouched by design work (see [section 12](#12-protected-files-and-content-rules)).

---

## 1. Direction and principles

The art direction is taken from [granola.ai](https://www.granola.ai/), from Granola's own note on its rebrand ("a new look for
Granola": a calm presence with energy underneath; approachable, a bit rough around the edges, sharp enough to feel like a serious tool;
the green kept but given a proper system), and from the 40 Granola website sections saved in the team's Mobbin collection. The note
names no colour values, so the reference palette was measured from the live site's computed styles (paper `#F7F7F2`, olive action
`#5B6F00`, lime `#B2C248`, text `#292929`); Jingalala's own values in section 2 differ and were chosen for contrast on its content.
What carries over is the system: warm paper, an olive-green action colour, a lime that carries emphasis, oversized friendly headlines,
pill-shaped controls, hairline-bordered soft cards, and product shown inside a window on a coloured stage. Jingalala keeps its own
identity (a job-search workspace, its logo, its words, its structure); no Granola asset, copy or layout is reproduced.

| Granola reference | What was taken | Where it lives in Jingalala |
|---|---|---|
| Navigation | Flat paper header with one hairline (2026-11-24 editorial pass; it was a floating pill): logo left, links centred, outlined Sign In and one green call to action | `components/Navbar.jsx`, `.nav-shell` `.nav-pill` (home.css) |
| Hero | Oversized headline, centred, product underneath | `components/Hero.jsx` |
| Product on a lime stage | Real capture on a coloured panel with engineering-paper hairlines (`.lined`); no drawn window chrome | `.stage` `.shot` (hero, final call to action) |
| Product chapters | One rounded panel per stage (Discover, Prepare, Apply, Track, Connect, Present): the reviewed wording beside the real capture shown large on a lined pane; panels alternate side and tone | `components/Chapters.jsx`, `data/tour.js`, `.chapter*` |
| How it works | The same six stages as six step cards: the real screen as a thumbnail, a number, a name, one plain sentence, and the whole card opens that screen in the demo; the two ways in sit under the grid | `components/HowItWorks.jsx`, `.step-card*` |
| Statement, workspace index, audience | One two-tone sentence; "Roles, resumes, replies. One workspace." with every screen as a chip into the demo; three situations tied to real screens | `Problem.jsx`, `WorkspaceIndex.jsx`, `Audience.jsx` |
| Dark panel | One inset forest panel on a hairline grid: the headline, then five promises (icon, plain heading, the reviewed sentence) and a card to the policies in a 3 x 2 grid; Gmail and data sit under it on `cream-2` | `components/Controls.jsx` (`.manifesto` `.promise`), `components/Trust.jsx` |
| Pricing | Plain headline, one shared Monthly / Annually switch with the "2 months free" badge, two cards in buying order (who it is for, price and what the first payment is, button, the monthly credits), then one "Included in both plans" panel | `components/Pricing.jsx` (also `/plans`), `.plan-card` |
| FAQ | Hairline accordion, round plus control | `components/FAQ.jsx` (native `<details>`) |
| Contact | Two calm cards | `components/Contact.jsx` |
| Closing call to action | White window on a lime stage | `components/FinalCTA.jsx` |
| Footer | Forest surface, link columns and a very large wordmark that fades out | `components/Footer.jsx`, `.site-footer` `.giant-mark` |

**Adopted:** palette logic, pill controls, window-and-stage product framing, soft cards, big wordmark footer.
**Adapted:** Granola's serif display face becomes Bricolage Grotesque (the brief's primary font); its black "Download" buttons
become Jingalala's moss-green "Get Started"; its dark band is forest green instead of near-black.
**Rejected, on purpose:** customer logo walls, testimonial and tweet grids, case-study cards, a team grid, "SOC 2" style claims and
halftone collage artwork. Jingalala has no customers, reviews or certifications to show, and the compliance checker forbids
inventing them. Sections such as "Trust" use plain statements the product enforces instead.

Principles

1. **One action colour.** Moss green means "do this". If something is moss and not clickable, it is wrong.
2. **Warm, not white.** Pages sit on paper; white is for cards that lift off it.
3. **Display for voice, Poppins for work.** Bricolage Grotesque for headlines; Poppins for everything you read, click or type.
4. **Dark is a surface, not a mode.** Forest green appears as one inset panel on the home page, the footer and the sign-in panel. There is no dark theme.
5. **Lime is emphasis, never status.** It highlights a phrase, frames a product shot, fills one band. Status uses its own pairs.
6. **Tokens, never hex.** Components use token class names. A raw `#hex` in a component is a bug (exceptions in section 13).

---

## 2. Colour

Every colour is defined once, in `src/styles/globals.css` inside `@theme`. Tailwind turns each `--color-*` into utilities
(`bg-*`, `text-*`, `border-*`, `ring-*`, `fill-*`, `stroke-*`), so `--color-cream` becomes `bg-cream`. Token **names** are stable
(`cream` = paper, `brand` = action green, `forest` = dark band); only their values changed in the redesign. There is no per-area
palette: `.pub` (public pages) and `.app` (product) share these values and differ only in shape and density.

### Surfaces and ink

| Token | Hex | Use |
|---|---|---|
| `cream` | `#F7F7F2` | Warm paper: page background |
| `cream-2` | `#EEEEE5` | Inputs, chips, hover fills, quiet bands |
| `paper` / `white` | `#FFFFFF` | Cards, the mobile call-to-action capsule, windows |
| `ink` | `#20241F` | Headings and primary text |
| `ink-2` | `#3E443B` | Body text |
| `muted` | `#5F655B` | Secondary text, captions, hints |
| `faint` | `#8F958A` | Placeholders and decoration only, **never real text** |
| `line` / `line-soft` / `line-strong` | `#E2E3D8` / `#ECECE3` / `#C9CCBB` | Card and input borders, dividers, outlined buttons |

### Brand greens

| Token | Hex | Use |
|---|---|---|
| `brand` (= `brand-500`) | `#4A6B17` | Primary buttons, active toggles, logo tile, selected states |
| `brand-hover` (= `brand-700`) | `#3A5512` | Hover and pressed background |
| `brand-deep` (= `brand-800`) | `#2F4510` | Green used **as text** on paper, pale and lime |
| `brand-tint` / `brand-100` | `#E4EDC9` | Soft fill: kicker pill, soft button |
| `brand-50` / `200` / `300` / `400` | `#F3F7E6` / `#CFE0A3` / `#B9D25A` / `#8CAB36` | Soft fills; accents on dark (`300` = `leaf`) |
| `brand-600` / `900` | `#416014` / `#223209` | Reserved shades |
| `leaf` | `#B9D25A` | The lime: stage panels, highlighter, band, accent on forest |
| `leaf-soft` | `#EAF1C8` | Tag chips, keyword highlight |
| `pale` | `#E5F0E2` | Check discs, icon tiles |

### Forest (dark bands)

| Token | Hex | Use |
|---|---|---|
| `forest` | `#173F2A` | Trust band, sign-in panel, "Best value" banner, help button |
| `forest-2` / `3` / `4` | `#1F5036` / `#112E1F` / `#194A33` | Raised and deepest surfaces on a band |
| `forest-50` ... `400` | `#E7F0EA` `#D0E2D6` `#A5C8B1` `#6FA687` `#3C7F58` | Light surfaces of the dark family |

On forest use `white` (11.8 : 1), `white/80` (8.2 : 1), `white/70` for the smallest copy (6.6 : 1) and `leaf` for accents (7.0 : 1).

### Pastels and status

| Token | Fill / text | Use |
|---|---|---|
| `sun` | `#F2C94C`, `sun-soft #FBF1D2`, `sun-deep #6F5200` | Warnings, mid scores, the "Demo" banner |
| `lilac` | `#DCD3F0`, `-soft #F1EDFA`, `-deep #54398F` | Tags |
| `sky` | `#BFDDF2`, `-soft #E8F3FB`, `-deep #1D5F8F` | Information |
| `success` | `#2F7D32`, `-soft #E4F2E5`, `-deep #1F5E26` | Positive |
| `warning` | `#B7791F` (graphics only, 3.6 : 1 on white), `-soft #FBF1D9`, `-deep #7A5200` | Caution; mid scores in rings and bars |
| `danger` | `-soft #FCE8E6`, `-deep #B42318` | Errors, destructive |
| `info` | `-soft #E8F1FB`, `-deep #1D5FA0` | Neutral information |

Status colours always pair a `-soft` fill with its `-deep` text and always carry an icon or words: colour is never the only signal.

### Measured contrast (WCAG 2.2, computed from the hex values)

| Pair | Ratio | | Pair | Ratio |
|---|---|---|---|---|
| ink on paper | 14.7 : 1 | | white on `brand` (primary button) | 6.2 : 1 |
| ink-2 on paper | 9.3 : 1 | | white on `brand-hover` | 8.4 : 1 |
| muted on paper / white / cream-2 | 5.6 / 6.0 / 5.1 : 1 | | `brand` as text on paper | 5.7 : 1 |
| muted on pale | 5.1 : 1 | | `brand-deep` on paper | 9.9 : 1 |
| ink on `leaf` | 9.3 : 1 | | `brand-deep` on `brand-100` (kicker) | 8.7 : 1 |
| `brand-deep` on `leaf` | 6.3 : 1 | | `brand-deep` on `leaf-soft` (tag chip) | 9.1 : 1 |
| paper on `forest` | 11.0 : 1 | | `leaf` on `forest` | 7.0 : 1 |
| success-deep on success-soft | 6.8 : 1 | | danger-deep on danger-soft | 5.6 : 1 |
| warning-deep on warning-soft | 6.2 : 1 | | info-deep on info-soft | 5.8 : 1 |
| `faint` on white (decoration only) | 3.1 : 1 | | white on danger-deep | 6.6 : 1 |

Rules: do not put `brand-400` or lighter green as text on paper; use `brand` or `brand-deep`. Never invent an in-between hex: add a
token to `@theme` first and add its measured pair here.

---

## 3. Typography

Two families, both open-licensed (SIL OFL) and **self-hosted** in `public/fonts/` (latin subset, `font-display: swap`):

| Role | Family | Files | Weights |
|---|---|---|---|
| Display: hero, page and section titles, card titles, wordmark, prices, step numerals | **Bricolage Grotesque** | `bricolage-grotesque-latin.woff2` (variable, 77 KB) | 500 to 700 (headings use 600, wordmark 700) |
| Everything else: body, buttons, nav, forms, tables, legal text, tooltips, app UI | **Poppins** | `poppins-400-latin.woff2`, `-500-`, `-600-` (8 KB each) | 400, 500, 600 |

Tokens: `--font-display`, `--font-sans` (Poppins) and `--font-mono`, which is **aliased to Poppins**: there is no third family.
`.font-mono` and `.tnum` give tabular numerals so prices and credit counts line up. Inter, Newsreader and IBM Plex Mono are gone.

Loading: `@font-face` is in `src/styles/globals.css`; `index.html` preloads the display face and Poppins 400/500 (the weights above the
fold); Poppins 600 loads on first use. Metric-matched fallbacks (`Bricolage Fallback`, `Poppins Fallback`, Arial with size and
ascent overrides) keep the layout steady while the files arrive. No third-party font host is contacted by the brand pages. The published candidate portfolio (`/p/:username`, `portfolio.css`) is a separate user-facing
surface with its own typefaces loaded from Google Fonts, so the CSP still lists `fonts.googleapis.com` and `fonts.gstatic.com`; it is not part of this system.

### Type scale

Display headings are fluid classes; everything else is ONE ten-step scale defined as `--text-*` tokens in `globals.css` (`@theme`).
Use the token class, never `text-[13.5px]`: a half-pixel or one-off size is a bug. The tokens set the size only (no line height), so a
paragraph keeps the line height it inherits or sets with `leading-*`. `lib/utils.js` (`cn`) tells `tailwind-merge` that these are font
sizes; without that it would read `text-small` as a colour and drop it next to `text-muted`.

| Class | Size | Use |
|---|---|---|
| `font-display text-hero-h1` | 40 to 72 px (fluid) | Home hero only |
| `font-display text-section-h2` | 32 to 56 px (fluid) | Section and page titles |
| `font-display text-card-h3` | 21 to 26 px (fluid) | Card and sub-section titles on the site |
| `text-display` | 40 px | Prices, one-line statements |
| `text-figure` | 28 px | Page titles in the app, plan names |
| `text-heading` | 24 px | Headings inside a page, big figures |
| `text-title` | 20 px | Card and dialog titles |
| `text-lead` | 18 px | Lead paragraphs, small display titles |
| `text-body-lg` | 16 px | Longer reading text, large buttons |
| `text-body` | 15 px | Running copy in cards and lists |
| `text-ui` | 14 px | Default interface text: nav, inputs, buttons, table cells |
| `text-small` | 13 px | Secondary text, compact controls, captions |
| `text-caption` | 12 px | Counts, badges, field labels, meta |

Nothing in the interface is smaller than 12 px. Tailwind's own `text-xs` (12) and `text-sm` (14) are on the scale and may stay. Not on
the scale on purpose: the printable résumé (`ResumeDocument.jsx`) and the published portfolio (`portfolio.css`), which are separate surfaces.

Numbers: one format everywhere, `fmtNumber()` in `src/lib/format.js` (en-US grouping, "1,500 AI credits"); never a raw number next to a unit and never `toLocaleString()` without a locale.

Rules: display text is `font-weight: 600` with `-0.03em` to `-0.04em` tracking and balanced wrapping (set once in `.font-display`, so a
stray `font-bold` cannot override it); body line height is 1.6 to 1.75; paragraphs stay under `--measure` (66 ch; legal text 700 px).
The display face is not used below 18 px (`text-lead`). On the public pages labels are sentence-case Poppins 500 (no small caps, no monospace); the product sidebar keeps its small uppercase section labels.

---

## 4. Spacing and layout

Base unit **4 px** (Tailwind's default spacing scale). Use the scale `4 8 12 16 20 24 32 40 48 64 80 96 120`; one-off values are bugs.

| Layout token | Value | Use |
|---|---|---|
| `--container` | 1200 px | `.wrap` maximum width |
| `--gutter` | `clamp(20px, 4vw, 40px)` | Horizontal padding of `.wrap` (20 px on phones) |
| `--section-y` | `clamp(72px, 9vw, 120px)` | Vertical padding of `.band` (`.band-tight`: 48 to 80 px) |
| `--measure` | 66 ch | Reading width |

| Gap | Value |
|---|---|
| Kicker to heading | 24 px (`mt-6`) |
| Heading to description | 20 to 24 px |
| Description to buttons | 32 to 36 px |
| Card grid | 12 px (phones/tablets), 16 px (desktop) |
| Card padding | 20 to 36 px (`p-5` to `p-9`) |

Breakpoints (Tailwind): `sm` 640, `md` 768, `lg` 1024, `xl` 1280, `2xl` 1536. Layouts are built mobile-first and re-composed (stack, reorder,
re-crop), not just scaled. Tested widths: 320, 360, 375, 390, 393, 414, 430, 768, 1024, 1280, 1440, 1600, 1920.

---

## 5. Shape, borders and elevation

| Thing | Value |
|---|---|
| Radius scale (one for the site and the app) | `md` 8 / `lg` 10 / `xl` 16 / `2xl` 20 / `3xl` 32 px, tokens in `globals.css` |
| Buttons, inputs, selects, tabs, segmented controls | `lg`, 10 px (the `.btn` classes and `ui.jsx` `Button`, `Input`, `Select` agree) |
| Cards (`.card`, plan cards, app panels) | `xl`, 16 px |
| Dialogs, sheets, the product frame | `2xl`, 20 px |
| Marketing stage panel | `3xl`, 32 px (`2xl` on phones); the capture inside it is `2xl` |
| Pills (`rounded-full` / 9999 px) | Only status badges, tags, chips, filter chips, progress bars, switches, dots, number discs and avatars, plus the floating mobile call-to-action capsule (the top navigation stopped being a pill in the 2026-11-24 editorial pass; the buttons inside the capsule still use `lg`) |
| Inputs | 10 px radius, 1 px `line-strong` border (`faint` in the app), `brand` border on focus |
| Borders | 1 px hairlines in `line`; strong outlines `line-strong`; the featured plan card uses `brand` |
| Elevation | `--shadow-subtle` (cards on hover, nav), `--shadow-lift` (windows, menus). No blur filters, no glass |

---

## 6. Components

All shared shapes live in `src/styles/public.css` (scoped to `.pub`, the wrapper of every public page); product-only shapes live in
`src/styles/app.css` (scoped to `.app`). Both read the same tokens.

| Component | Class / file | Definition |
|---|---|---|
| **Primary button** | `.btn` | Moss, 10 px radius, white 500 text, 48 px tall (`.btn-lg` 52 px). Hover `brand-hover`, active moves 1 px |
| **Soft button** | `.btn .btn-soft` | `brand-100` fill, `brand-deep` text |
| **Outline button** | `.btn .btn-ghost` | Transparent, `line-strong` border; hover white with an ink border |
| **On a dark band** | `.btn-on-dark`, `.btn-line-on-dark` | Lime fill with ink text; white outline |
| **Text link** | `.link` | Ink with a hairline underline that turns moss on hover |
| **Navigation** | `Navbar.jsx`, `.nav-pill` `.nav-link` `.nav-sheet` (home.css) | Flat header, 68 px, one hairline; links and the current page (`brand-100`) use the 10 px control radius; Sign In is an outlined small button; the mobile menu is a full-width overlay sheet |
| **Chip** | `.tag-chip` | Small `leaf-soft` tag |
| **Highlighter** | `.marker` | Lime bar behind the lower part of a phrase; one per heading at most |
| **Shot** | `components/ProductShot.jsx`, `.shot`, `.shot-crop` | A real capture in a hairline frame with a shadow. Below 640 px it swaps to a real phone layout of the same screen (`<name>-m.webp`), shown whole; the desktop capture is never cropped or zoomed |
| **Stage** | `.stage` (`-quiet`, `-forest`) | The panel a shot sits on. Lime is reserved for the two moments: the hero and the closing call to action. The product chapters use tonal panes (`leaf-soft` on `cream-2`, `cream-2` on `paper`) so lime stays a moment, not a pattern |
| **Card** | `.card`, `.card-quiet`, `.card-hover` | White or `cream-2` card, 16 px radius, 1 px hairline; hover lifts 2 px |
| **Icon tile** | `.icon-tile` | 44 px square, 10 px radius, `pale` fill, green glyph |
| **Step numeral** | `.step-n` | 36 px moss disc, white numeral (real text) |
| **Check disc** | `.tick` | 24 px `pale` disc with a green check; lists of things that are true |
| **Rows** | `.rows` | Hairline-separated list items inside a card |
| **Plan card** | `.plan-card` (`components/Pricing.jsx`, shared with `/plans`) | 16 px radius, billing switch, featured card has a moss outline; CTA uses the 10 px control radius |
| **FAQ** | `components/FAQ.jsx` | Native `<details name="faq">`; 64 px rows; a round plus control that rotates |
| **Form field** | `Contact.jsx` | 48 px inputs, 10 px radius, visible label above, errors in a `danger` notice with an icon |
| **Footer** | `Footer.jsx`, `.site-footer` `.giant-mark` | Forest; link columns, operator line (readable on dark), a legal row listing all four policies, decorative wordmark (`aria-hidden`, a solid lime tint at 3.3:1 faded with a mask) |
| **Policy switcher** | `LegalPage.jsx` (`<nav aria-label="Policies">`, reuses `.nav-link`) | The four policies side by side beside "Back to home"; the current one is `aria-current="page"` |
| **Mobile CTA** | `MobileCta.jsx` | Capsule bar with price and a green 10 px button; appears after the first screen, steps aside near the footer |
| **Logo** | `components/Logo.jsx` (the one logo: site, sign-in, sidebar, footer) | The mark from `public/logo-mark.png` (leafy J with a rocket, transparent PNG, also the favicon); Bricolage wordmark with no trailing dot; cream tile behind the mark on dark. Variants `nav` (34 px) and `footer` (40 px) |
| **Letter avatar** | `ui.jsx` `Avatar` | Six quiet tints from the palette (letter contrast 8.6 to 12.2 : 1) chosen by a stable hash of the company name, with an inset hairline; a real logo replaces it. No rainbow |
| **Product shell** | `src/app/DashboardLayout.jsx`, `ui.jsx` | Sidebar, `Button`, `Badge`, `Notice`, credit `.meter`, `.nav-active` bar. Each screen sets its tab title from its sidebar label ("Jobs · Jingalala") |
| **More menu** | `src/app/MoreMenu.jsx` (`MoreMenu`, `MenuItem`); used by Applications | An outline "More" button (`MoreHorizontal`, `aria-haspopup="menu"`, `aria-expanded`) opening a right-aligned `role="menu"` of `role="menuitem"` buttons. **Purpose:** keep one primary action (Add) in a crowded page header and put secondary or occasional actions one tap away instead of letting the header wrap. **What belongs inside:** actions used rarely or once per setup, never the page's main action and never anything destructive without its own confirm. On Applications: Copy job email address (its `sub` line shows the address), Write email (**only below `lg`**; from `lg` it is an inline button instead), Connect Gmail / Disconnect Gmail. Search, Inbox (it carries the unread badge), Sync, Retry sync and Add stay in the header. **Keyboard and focus:** Enter, Space or a click opens it and moves focus to the first item; Arrow Up/Down move between items (they wrap); Escape closes it and returns focus to the button; a click outside or choosing an item closes it. Items are 40 px tall, 44 px below `md`. **Responsive:** the header's actions wrap, search takes its own full-width row below `sm`, and the menu stays anchored under its button. **Gmail items:** shown in the demo (where Connect Gmail says "(demo)" and only simulates a connection) and in the live app only when the server has Gmail connection available (`conn.available`); otherwise the menu holds just the job address and Write email. Connect Gmail is disabled while a connection is pending, and Disconnect Gmail replaces it once connected. Sync appears in the header only while connected, and Retry sync only after a failed sync. The module is separate so it ships in the lazy Applications chunk, not the entry chunk |
| **Portfolio preview** | `src/app/pages/PortfolioPage.jsx` `PreviewBody`, `components/PortfolioView.jsx` (`embedded`) | The preview renders the same `PortfolioView` as `/p/<username>`, so it cannot drift from the public page. **Draft preview** shows the editor's current draft (labelled "only you can see this"). **Visitor view** (enabled once published) shows the published snapshot: live it is fetched from the public endpoint the hosted page uses, so edits not yet published are not in it; the demo shows the sample. A Desktop / Tablet (768) / Phone (390) group sets the frame width. `.pf` is a CSS container (`container: pf / inline-size`) and its layout breakpoints and fluid sizes use `@container pf` and `cqi` rather than `@media` and `vw`, so the frame lays out as a real device would. Embedded, the page drops its own `header`/`main`/`footer` landmarks and its section links scroll inside the frame. The page's look (Syne + Newsreader, saffron on Prussian night, light and dark) is deliberately its own and is not the product's Paper & Moss |

States: every control defines default, hover, focus-visible, active and disabled, and (where it saves data) a loading state. Disabled controls drop to
60% opacity with a not-allowed cursor; loading buttons keep their size and change their label ("Opening...", "Deleting...").

---

## 7. Accessibility

- Body text is at least 4.5 : 1 everywhere (section 2); large text at least 3 : 1. `faint` is decoration and placeholders only.
- **Focus ring: 2 px `brand`, 3 px offset**, visible on paper, white, lime and (via `.on-dark`) forest, where it turns lime.
- Colour never carries meaning alone: status badges, errors and the plan switch also use text or icons.
- Touch targets are at least 44 x 44 px on phones: nav buttons, form controls, footer links, FAQ rows, plan-card links.
- Semantic landmarks: skip link, `<header>`, `<nav aria-label>`, `<main id="main-content">`, `<footer>`; one `<h1>` per page and an ordered heading outline.
- The FAQ is native `<details>`, so keyboard and screen-reader behaviour is the browser's own and every answer is in the static HTML.
- Decorative elements (window dots, stage, giant wordmark, icon tiles) are `aria-hidden` or empty of text.
- `prefers-reduced-motion` removes the section reveal, the hover lift and every transition (`globals.css`, `public.css`, `app.css`).

---

## 8. Motion

Restrained, opacity and transform only: one scroll entrance per block (`components/Appear.jsx`: one shared IntersectionObserver for the whole page,
opacity plus a 26 px rise, 0.7 s; product captures rise 40 px and settle). The server HTML and the first client render never hide anything:
the "pending" state is set from an effect and only on elements that start below the fold, a 6 s timer reveals anything left, and under
reduced motion nothing is ever marked. The hero carries no entrance state (its headline and capture are the first paint); its highlighter
sweeps in once with a CSS animation. The two-tone statement settles from `muted` to `ink` as it scrolls, only where `animation-timeline: view()` exists.
A 3 px lift on a hovered capture, a 150 to 200 ms colour step on buttons, a rotating plus on the FAQ. No parallax, no continuous background
animation, no scroll-jacking, no shaders or video. Everything is off under reduced motion and content is visible without JavaScript.

Lazy sections (`components/deferred.jsx`) reserve their measured height per width range (`heights: [<640, 640-767, 768-1023, 1024+]`, CSS variables
in home.css), and `ProductShot` hands the browser both capture proportions (`--ar`, `--ar-m`), so nothing below the fold moves while
images load. Re-measure the `heights` in `PublicRoutes.jsx` whenever a home section changes height (the measuring scripts are in
`shots/unslop/tools`: `heights.mjs`, `h2.mjs`, which must show zero drift between unscrolled and scrolled). In-page links go through
`lib/scrollToSection.js`, which re-checks the landing position after the lazy content settles.

---

## 9. Responsive behaviour

- **Navigation:** the flat header stays on every size; below `lg` the links move into a full-width overlay sheet opened by a 44 px button.
- **Hero:** centred and stacked at every width; exactly one screen from 640 px up (`.hero` has a definite height, `clamp(720px, 100svh - 72px, 960px)`), with the job-board capture on a lime stage running off the fold; natural height on phones, where the stage shows the real phone layout of the job board (job cards, readable at 1:1) instead of a shrunken table.
- **Product chapters:** text beside the capture at `lg` (4 : 7 columns, sides swap on even chapters), stacked below with the phone capture of the same screen under 640 px; the pane centres the capture when the text is taller. **How it works:** three step cards across from `lg`, two from `sm`, one on phones. **Pricing:** two plan cards from `md`, stacked below; the banner spacer is hidden when stacked.
- **Pricing:** two plan cards from `md`, stacked below; the banner spacer is hidden when stacked.
- **Footer:** four link columns, two across on phones; the wordmark scales with the viewport (`20.5vw`, capped at 280 px).
- **Legal pages:** a sticky "On this page" list at `lg`, a single column below; the policy switcher wraps under "Back to home" on phones.
- **Support and the step lists (About, Pricing):** on phones the three contact cards are compact icon-and-text rows, the numbered steps put the numeral beside the title and run the text full width, and a seventh "Common requests" card spans both columns instead of sitting alone.
- **Portfolio page (`/p/:username`):** layout follows the page's own width (container queries). Below 720 px there is no 3D hero, so the hero is sized to its content, the stats sit in a two-column grid and links get 44 px targets.
- Verified: no horizontal overflow at 320 to 1920 px on every public page, the app screens, sign-in and plans.

---

## 10. Imagery and brand assets

- **Product first.** Marketing visuals are unedited captures of the `/demo` workspace (sample data, labelled as such) in
  `public/assets/product/`, each in two shapes: the desktop pane `<name>.webp` (content pane of the app at a 1440 x 900 window, no sidebar,
  the demo banner kept, about 1208 x 790) and a phone layout `<name>-m.webp` (a 360 px wide window at 2x, so 720 px wide, about 600 to 640 css px tall).
  Names: `jobs`, `jobs-filters`, `resume`, `job-detail`, `applications`, `founders`, `portfolio`. **Re-shoot all of them whenever the app UI changes.**
  Screens: `/demo/jobs` (also with Filters open), `/demo/resume/job_5` after saving the sample profile through "Enter it by hand" (the per-job ATS view),
  `/demo/jobs?job=job_1` (the open job), `/demo/applications`, `/demo/founders` and `/demo/portfolio` with "Preview draft" open, with the Help launcher
  hidden; clip, then save as webp (quality about 0.88 desktop, 0.8 phone). A phone frame may start below a screen's sticky header or tab row when that part
  is not presentable on phones, but it is never edited or composed; the caption under every shot says "Demo workspace, sample data." Sizes are set in
  `Chapters.jsx`, `Audience.jsx`, `Trust.jsx` and `Hero.jsx` and served by `components/ProductShot.jsx` (`<picture>`, so a phone downloads only the phone image).
- **Photography:** Pexels only (free for commercial use), self-hosted in `public/assets/images/` with credits in `src/data/images.js`;
  never hotlinked, never Pinterest. The redesigned pages currently use product captures only.
- **Generated brand assets** (not stock): `public/favicon.png`/`favicon.ico`, `apple-touch-icon.png` (180), `icon-192.png`, `icon-512.png` (the mark on a cream
  square, inside the maskable safe zone) and the 1200 x 630 social card `og-image.png` (headline, logo, a hero capture on a lime stage).
  They contain hex values because an image cannot read CSS tokens: `#4A6B17` (brand), `#B9D25A` (leaf), `#F7F7F2` (cream), `#20241F` (ink).
- Every `<img>` has `alt`, intrinsic `width`/`height`, `decoding="async"`, and `loading="lazy"` below the first screen (the hero capture is `fetchpriority="high"`).

---

## 11. Performance

Fonts are self-hosted and preloaded (about 100 KB for the three above-the-fold files); there is no third-party font request. The entry chunk
stays near 100 KB, below-the-fold sections load on demand (`components/deferred.jsx`), pages are route-split and pre-rendered to static HTML,
and decorative effects are CSS-only (no blur, no filters, no video). Layout shift is guarded by intrinsic image sizes, metric-matched font
fallbacks and fixed-height placeholders for deferred sections.

---

## 12. Protected files and content rules

Design work edits CSS, class names and layout. It must not change the wording, values or behaviour of:

`src/data/business.js` · `src/data/legal.js` · `src/data/plans.js` · `src/data/seo.js` · `scripts/check-compliance.mjs` ·
`src/components/LegalPage.jsx` (presentation only) · `src/components/BusinessIdentity.jsx` (presentation only).

Forbidden on every public page (enforced by `npm run compliance` and `tests/test_site_compliance.py`): invented testimonials, customer
logos, user or job counts, "#1" or "award winning" claims, certifications, free-plan or free-trial wording, refund promises, "coming soon"
or "test mode" wording, and any third-party name that implies a customer or partner. Pricing figures are derived from `plans.js`; the page
says "all payments are final and non-refundable" next to every purchase button.

---

## 13. Extending the system

1. Add the token to `@theme` in `src/styles/globals.css`, with a measured contrast pair.
2. Use it through its utility name (`bg-yourtoken`) or `var(--color-yourtoken)` in CSS and inline styles.
3. Document it in section 2.
4. Run `npm run check` (types, tests, build, pre-render, compliance) and look at the page at 390 px and 1440 px.

Raw hex is allowed only in: the generated brand images (section 10), the Google and LinkedIn sign-in marks (`SignInPage.jsx`, third-party
brand colours), `src/mocks/` (fixture data; the interface no longer reads colours from it, letter avatars use palette tints), the published candidate portfolio (`portfolio.css`, `portfolioView.js`: its own palette and typefaces), and the printable
résumé (`ResumeDocument.jsx`, which must stay print-safe and neutral).

### File map

```
jobify/
  index.html                       font preloads, theme colour, page shell
  public/fonts/                    self-hosted Bricolage Grotesque + Poppins (latin woff2)
  public/assets/product/           /demo captures used by the public pages
  src/styles/globals.css           @font-face, @theme tokens, type scale, focus, selection, scrollbars, reveal
  src/styles/public.css            public layer (.pub): layout, buttons, stages, shots, cards, plan cards, footer mark
  src/styles/home.css              home page layer (.pub): editorial type, flat header, hero, statement, chapters, path, dark panel, footer, entrance
  src/styles/app.css               product layer (.app): radius scale, nav bar, meter, plan card CTA
  src/components/                  public pages and sections (Navbar, Hero, Problem, WorkspaceIndex, Chapters, Audience, HowItWorks, Controls, Trust, FAQ ... Footer, LegalPage)
  src/data/tour.js                 the six stages (reviewed wording) shared by Chapters and HowItWorks, and the workspace chips
  src/app/                         signed-in product and the /demo workspace
  docs/design-system/README.md     this file
```
