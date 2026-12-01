# SwapCircle redesign — implementation brief for restyling agents

Read `/Users/rayyanafzal/SwapCircle/docs/superpowers/specs/2026-07-06-ui-redesign-design.md` first.
This file is the practical how-to. The dev server runs at http://localhost:3000.

## Hard constraints

1. **Zero logic changes.** Keep every import of hooks/services, every prop, handler, state variable,
   route, `aria-*`, `data-testid`, and conditional branch exactly as-is. You change classNames,
   inline styles, decorative JSX structure (wrappers, ornaments, icons), and CSS only.
2. **No copy changes.** Jest tests assert on text. Do not reword user-facing strings.
   (Adding a purely decorative glyph in a separate element is OK.)
3. Tailwind v4 is configured via `@theme` in `src/app/globals.css` — `tailwind.config.js` is inert.
   Do NOT edit globals.css, layout.js, or theme.js (owned by the coordinator). If a token you
   need is missing, approximate with arbitrary values (e.g. `rounded-[20px]`).
4. If the component has a `.test.js`, run it after your edits:
   `cd /Users/rayyanafzal/SwapCircle/Frontend && npx jest <file> --silent`.
   If a test fails ONLY because it asserts an old className, update that assertion; otherwise fix your edit.

## Token vocabulary (Tailwind utilities available)

Colors (as `bg-*`, `text-*`, `border-*`, `ring-*`):
`paper` #F4F1EA page bg · `surface` #FDFCF8 cards/inputs · `ink` #171512 text/strong borders ·
`ink-soft` #55524A secondary text · `ink-faint` #8B867B tertiary/placeholder · `line` #E2DDD0 hairlines ·
`accent` #2733E3 ultramarine · `accent-deep` #1B25C4 · `accent-wash` #E6E8FB chips/selected ·
`pop` #F2E84B rare butter highlight · `ok`/`ok-wash` · `err`/`err-wash` · `warn`/`warn-wash`.

Fonts: `font-display` (Ufficio Display — h1/h2/h3 get it automatically from base CSS),
`font-sans` (Familjen Grotesk, default body), `font-mono` (Spline Sans Mono).

Ready-made classes in globals.css:
- `.btn-primary` ink pill (hover→ultramarine) · `.btn-accent` ultramarine pill · `.btn-secondary` ink-outline pill (hover fills ink)
- `.input-swapcircle` (surface bg, 12px radius, ink focus + wash ring) · `.search-tube` pill search input
- `.card-swapcircle` surface + line border + 20px radius
- `.microlabel` = mono 11px uppercase tracked — USE FOR: tags, sizes, conditions, statuses, timestamps,
  locations, counts, form labels, breadcrumbs, table headers
- `.chip-credit` = mono pill in accent-wash for credit amounts. Render credits as `● {n} CR` (e.g. `● 3 CR`)
  where layout allows, or just the number in display font for big stats.
- `.modal-backdrop` ink-tinted blur backdrop
- `.rise` + `.rise-1`…`.rise-4` staggered load reveal · `.marker-pop` butter underline for one headline word
- shadow token for floating layers: `shadow-float` / `shadow-float-sm` (Tailwind arbitrary: `shadow-(--shadow-float)`
  won't be needed — `shadow-float` utility exists via @theme)

## Recipe rules

- **Buttons:** replace any `bg-blue-*`, `bg-swapcircle-primary`, `rounded-lg/md` button styling with
  `.btn-primary` / `.btn-accent` / `.btn-secondary` / `.btn-credit`. Destructive: keep pill shape,
  `bg-err text-white hover:bg-[#A83224] border border-err`.
- **Cards/panels:** `bg-surface border border-line rounded-[20px]`, hover → `hover:border-ink transition-colors duration-200`. NO drop shadows on in-flow cards.
- **Images in cards:** wrapper `rounded-[14px] overflow-hidden border border-line`; hover scale image
  `group-hover:scale-[1.03] transition-transform duration-300`.
- **Inputs/selects/textareas:** `.input-swapcircle` (append custom padding classes as needed).
- **Badges/status tags:** pill + `.microlabel` + wash bg, e.g. available `bg-ok-wash text-ok`,
  pending `bg-warn-wash text-warn`, unavailable/swapped `bg-paper text-ink-faint border border-line`,
  condition `bg-surface/90 backdrop-blur-sm text-ink border border-line`.
- **Modals:** backdrop `.modal-backdrop fixed inset-0 z-*`; panel `bg-surface rounded-[20px] border border-line shadow-float animate-fade-in`, generous padding (p-6/p-8), title is h2/h3 (display font auto).
- **Toasts/popovers/dropdowns:** `bg-surface border border-line rounded-2xl shadow-float-sm`.
- **Avatars:** circular, `border-2 border-ink` (ring motif). Username display: `font-medium text-ink`,
  with `@handle`-style secondary in `.microlabel text-ink-faint` where both appear.
- **Old palette cleanup:** replace ALL `bg-gray-*`, `text-gray-*`, `bg-blue-*`, `text-blue-*`,
  `bg-white`, `border-gray-*`, gradients like `bg-gradient-to-r from-swapcircle-very-light-blue…`
  with token equivalents. Solid paper/surface planes separated by hairlines — no tinted gradient bands.
- **Headings:** rely on base h1–h3 = Ufficio. Sizes: page titles `text-4xl md:text-5xl`, section titles
  `text-3xl md:text-4xl`, card titles `text-lg`. Remove `font-serif`, `heading-script`, `font-bold` on
  h1–h3 (single-weight display face — bold is faux). Add `tracking-tight` where cramped.
- **Big numbers** (credits balance, stats, prices): `font-display text-3xl+`.
- **Spacing:** sections `py-16 md:py-24`; keep max-w-7xl containers. Prefer generous whitespace.
- **Motion:** `transition-colors duration-200` default; never `hover:-translate-y-*` or scale on buttons.
- **Loading states:** replace text-only "Loading..." with a spinner: circular ring
  `w-8 h-8 rounded-full border-2 border-line border-t-accent animate-spin mx-auto` (keep any loading text for tests).
- **Empty states:** center, a large `◯` in `font-display text-5xl text-ink-faint` (decorative,
  aria-hidden) above the existing message, then CTA button.

## Definition of done per file
- No leftover `gray-`, `blue-`, `swapcircle-` Tailwind color classes unless intentionally mapped.
- Fonts: no `font-serif` / `heading-script` / `script-font` remain.
- Related tests pass.
- Report back: files changed + one-line summary each + any test updates made.
