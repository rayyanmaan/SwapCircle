# SwapCircle UI Redesign — "Studio Circular"

**Date:** 2026-07-06 · **Scope:** Frontend visual layer only. Zero behavior/backend/API changes.

> **Update (final direction):** After trialling Ufficio Display and then Kulturë Type, the
> display face is **Bagnard** — an old-style serif by Sébastien Sanfilippo (OFL,
> `public/fonts/Bagnard.woff2`), chosen for clarity + character. Everywhere this doc says
> "Ufficio Display," read "Bagnard (serif)." This is now a **two-font system**: Bagnard for
> display/headings/big-numbers, **Familjen Grotesk** for body AND labels (the `.microlabel`
> style is uppercase-tracked Familjen, no monospace). The **logo** is the user's own Canva-made
> "swoocircle" wordmark (sw + two overlapping rings for "ap" + circle), used directly as a
> trimmed, transparent PNG asset (`public/swoocircle-logo.png`) via `components/Logo.js`.

## Concept

SwapCircle is a campus clothes-swap platform. The redesign leans into the **circle** — the shape
already in the name, the logo, and the circular-fashion mission — executed as a warm, editorial,
studio-minimal system: cream paper, ink text, one electric ultramarine accent, geometric display
headlines set in **Ufficio Display**, and monospaced micro-labels for tags/statuses/credits.
The old look (default grays, generic blue, Dancing Script + Garamond + Geist mix) is fully replaced.

## Typography

| Role | Font | Usage |
|------|------|-------|
| Display | **Ufficio Display** (self-hosted woff2, weight 500) | h1–h3, hero, section titles, big numbers (credits), logo wordmark |
| Body | **Familjen Grotesk** (next/font/google, 400–700) | all body text, buttons, forms, nav |
| Micro | **Spline Sans Mono** (next/font/google, 400/500) | uppercase tracked labels: tags, condition badges, statuses, counts, timestamps, input labels |

- CSS vars: `--font-display`, `--font-body`, `--font-mono`. Tailwind: `font-display`, `font-sans`, `font-mono`.
- Ufficio ships in one weight (500): hierarchy comes from SIZE and CASE, never faux-bold.
  Headlines: tight leading (1.02–1.1), slight negative tracking (-0.01em to -0.03em).
- Micro-labels: `font-mono text-[11px] uppercase tracking-[0.14em]`.
- **Licensing:** `public/fonts/UfficioDisplay-Medium.woff2` is the free-to-try/specimen build.
  Buy a license at giuliaboggio.xyz before production (see `public/fonts/README.md`).

## Color — tokens (CSS vars in globals.css, mirrored in theme.js)

```
--paper:        #F4F1EA   page background (warm bone)
--surface:      #FDFCF8   cards, modals, inputs
--ink:          #171512   primary text, strong borders
--ink-soft:     #55524A   secondary text
--ink-faint:    #8B867B   tertiary text, placeholders
--line:         #E2DDD0   hairline borders
--line-strong:  #171512   emphasis borders (cards hover, inputs focus)
--accent:       #2733E3   ultramarine — buttons, links, active states, logo ring
--accent-deep:  #1B25C4   hover
--accent-wash:  #E6E8FB   credit chips, selected states, washes
--pop:          #F2E84B   sparse butter-yellow highlight (hero marker, "new" badges) — use rarely
--ok: #1D7A4F / --ok-wash: #E4F0E9
--err: #C43D2B / --err-wash: #F9E8E4
--warn: #A96E00 / --warn-wash: #F7EEDA
```

Old `--swapcircle-*` var NAMES stay as aliases mapped to new values so nothing breaks,
but components migrate to the new utilities as they're touched. No dark mode — light only
(remove the old `prefers-color-scheme` override).

## Shape, depth, motion

- **Radius:** buttons/tags/chips = pill (9999px). Cards/modals = 20px. Images inside cards = 14px. Inputs = 12px.
- **Borders over shadows:** 1px `--line` borders; hover → `--line-strong`. Shadows only on
  floating layers (modals, dropdowns, toasts): soft ink-tinted `0 16px 40px -12px rgba(23,21,18,.18)`.
- **Buttons:** `.btn-primary` ink-filled pill (bg `--ink`, text paper; hover bg `--accent`);
  `.btn-accent` ultramarine pill; `.btn-secondary` 1px ink-border pill on transparent, hover fills ink/paper-text.
  All: `font-medium`, no translateY jumps — background/color transitions 180ms.
- **Cards (ListingCard):** flat on paper — image block (rounded 14, 1px line border, hover: border-ink +
  img scale 1.03) + text below; credits shown as mono chip `● 3 CR` in accent-wash; condition as mono badge.
- **Inputs:** surface bg, 1px line border, radius 12, focus = border-ink + 3px accent-wash ring.
- **Motion:** 180ms ease default. Homepage hero staggered fade-up on load. Modal: fade + 8px rise.
  Respect `prefers-reduced-motion`.

## Signature elements

1. **Ring motif:** the logo is the wordmark "SwapCircle" in Ufficio with an ultramarine ring/disc
   replacing decoration; section headers may carry a small `◯` mono glyph prefix.
2. **Marquee-free hero:** huge Ufficio headline ("Wear it in circles." style copy, size clamp 3–6rem),
   underlined keyword with `--pop` marker stroke, two pill CTAs, mono stat strip (items / swaps / campuses).
3. **Mono microdata everywhere:** sizes, conditions, locations, timestamps → uppercase mono microlabels.
4. **Ticket-stub credit chip:** credits rendered `● N CR` in mono inside accent-wash pill.

## Files & rollout

1. **Core:** `globals.css` (full rewrite: tokens, base, utilities), `src/styles/theme.js`,
   `src/app/layout.js` (fonts: localFont Ufficio + Familjen Grotesk + Spline Sans Mono; drop
   Geist/Dancing Script/EB Garamond), `Logo.js`.
2. **Shell:** Header, Footer, NotificationCenter trigger.
3. **Home:** HeroSection, ValueProposition, page.js sections.
4. **Browse:** ListingCard, ItemCard, ListingsGrid, FilterSidebar, SearchBar, SortDropdown, browse/page.js.
5. **Auth:** AuthModal, auth/verify, auth/reset, GuestRoute/ProtectedRoute fallbacks.
6. **Product:** ProductDetail, product pages, EditItemForm, UploadForm, ImageUploadModal.
7. **Account:** Profile, Settings, SwapHistory, SwapRequests, profile pages, settings page.
8. **Overlays:** ConfirmationModal, PaymentModal, UpgradeModal, SwapProcessingModal, SwapSuccessModal,
   ShareModal, ReportModal, Toast, ToastNotification, NotificationContainer, StarRating, RatingDisplay.
9. **Static:** membership, contact, terms, privacy, cookies, refund-policy.

**Constraints for every file:** keep all logic, props, handlers, routes, test-ids and accessibility
attributes intact; classNames/inline-styles/copy-level visual markup only. Existing Jest tests must pass
(they assert behavior/text, not styles — where they assert classes, update test expectations to match).
