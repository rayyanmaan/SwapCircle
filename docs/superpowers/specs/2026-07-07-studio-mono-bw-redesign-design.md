# SwapCircle Redesign — "Studio Mono" (Black & White)

**Date:** 2026-07-07 · **Scope:** Frontend visual layer only. Zero backend / API / route / business-logic changes. All existing Jest tests keep passing.

Supersedes the visual language of the earlier "Studio Circular" redesign. This is a full aesthetic pivot to a sharp, minimal, monochrome system.

## Direction

Clean, futuristic, editorial-minimal. **Black on warm near-white.** No color except restrained state signals. Hierarchy comes from **size, case, weight, and hairlines** — never hue. Everything is **sharp-cornered** and grid-aligned. Geist typeface throughout.

## 1. Design tokens (globals.css `@theme` + theme.js)

**Type**
- Display + body: **Geist** (`next/font/google`), replacing Bagnard.
- Labels / meta / numbers-as-data: **Geist Mono**, replacing Familjen-as-mono.
- Tokens: `--font-display` = Geist, `--font-sans` = Geist, `--font-mono` = Geist Mono.
- **Uppercase** (`text-transform: uppercase` + tracking): display headlines, nav, buttons, eyebrow kickers, all micro-labels (size/condition/credits/timestamp/section labels). **Sentence case**: body copy, card/item titles, input values, long-form legal text.

**Color** — retarget existing tokens so all ~178 `accent`/blue usages flip at once:
```
--paper:        #FAFAF7   page background (warm near-white)
--surface:      #FFFFFF   cards, modals, inputs
--ink:          #141414   primary text, fills, strong borders
--ink-soft:     #5C5C58   secondary text
--ink-faint:    #9A9A94   tertiary / placeholders
--line:         #E4E3DD   hairline borders
--line-strong:  #141414   emphasis borders / active
--accent:       #141414   (was ultramarine) → now ink, so "accent" utilities read black
--accent-deep:  #000000   hover
--accent-wash:  #F0EFEA   was pale-blue wash → now light grey wash (selected/among)
STATE (kept, muted, usability only):
--ok:   #3B7A57   --ok-wash:  #EEF3EF
--err:  #B4463A   --err-wash: #F6EDEB
--warn: #8A6D3B   --warn-wash:#F3EEE4
```
Also fix hardcoded hexes in `theme.js` and any inline `#2733E3/#1B25C4/#E6E8FB`. Remove the `--pop` yellow marker (or set to ink) — the hero keyword underline becomes an ink rule, not a yellow highlight.

**Shape** — sharp everywhere:
- Border-radius → **0** on cards, buttons, inputs, modals, chips, tabs, avatars, images.
- Implemented by (a) setting the custom component classes (`.btn-*`, `.card-swapcircle`, `.input-swapcircle`, `.chip-credit`, `.modal`, `.swap-history-tabs`, etc.) to `border-radius:0`, and (b) a repo sweep converting Tailwind `rounded-*` utilities (`rounded-[Npx]`, `rounded-lg/xl/2xl/3xl/full`) to `rounded-none`.
- Depth = **1px `--line` borders + hairline grids** (2px-gap grids where cards tile). Shadows removed or reduced to a single faint float for true overlays (modals/dropdowns) only.
- Buttons: ink-filled square (`.btn-primary`), hairline-outline square (`.btn-secondary`), mono-uppercase labels.

## 2. Iconography — remove ALL emojis + empty-`◯` placeholders

A single consistent **line-icon set** (`components/icons/` or an `Icon` component): inline SVG, `1.4` stroke, square caps, `currentColor`, no fills. No emoji anywhere in the app.

Replacements:
| Current | Becomes |
|---|---|
| `◯` empty-state (no items) | garment / hanger line glyph |
| `◯` (no swaps) | swap-arrows glyph |
| `◯` (no notifications) | bell glyph |
| `◯` (no requests) | inbox glyph |
| spinner `◯`/`animate-spin` rings | consistent thin **rotating arc** spinner (SVG) |
| tier emojis 🔄 ⭐ 💎 | swap-arrows / bookmark / diamond-outline |
| toast ✓ ✨ 🔒 | check / spark-minus / lock line icons |
| star rating ★ | monochrome line/filled star glyph |
| any decorative emoji | removed or line icon |

## 3. Component & page restructures

Consistent shell, spacing scale, and label system across **Header, Footer, Profile, SwapRequests, SwapHistory, NotificationCenter, Settings, membership/subscription, ProductDetail, UploadForm/EditItemForm, AuthModal, all modals/toasts, browse + cards**.

- **Filters (FilterSidebar):** restructured into edgy minimal **square toggle-chips** grouped under mono-uppercase labels; active = ink fill, hairline dividers between groups, one-tap "clear". Tighter, scannable, keyboard-friendly.
- **Profile:** square avatar, mono stat row (hairline-separated), tab bar with an ink underline active state; cleaner section blocks.
- **SwapRequests / SwapHistory / Notifications:** list rows with a leading line-icon + mono meta + clear action affordances; explicit, on-brand empty and loading states (no `◯`).
- **Settings:** grouped hairline rows, square controls.
- **Membership / subscription cards:** square, hairline, "Most popular" = ink border + mono kicker (no emoji tier icon → line mark).

## 4. Clothing-rack carousel (rebuild `ClothingCarousel.js`)

- **No arrows.** **Hover-to-spin**: pointer position over the component drives continuous rotation (left/right of center → direction + speed); pointer drag also spins; momentum, faster than the old step carousel.
- **More cards** (~10–12) so the ring reads full.
- **Remove hangers.** Each card hangs on a thin **string/line** dropping from a circular **rod** (the elliptical rail stays as the rod). **Remove the base / lower handle / shelf** — just the floating rod + strung cards.
- More **3D & dynamic**: real perspective, depth-based scale + fade + z-order; smooth continuous motion.
- Cards = **minimal sharp-cornered rectangles**, image + one-line mono meta.
- Real featured items fill the front; clean placeholders fill the rest. Client-gated render (no SSR hydration mismatch). Respects `prefers-reduced-motion` (slow idle auto-rotate instead of hover-spin).

## 5. Logo

**Unchanged.** Keep the existing `public/swoocircle-logo.png` wordmark exactly as-is (default `h-14`).

## 6. Deliverables

- `CLAUDE.md` at repo root: project overview, run commands (frontend + backend), architecture, and the **Studio Mono** design-system rules (tokens, type, uppercase policy, sharp corners, icon set, no-emoji rule) so future work stays consistent.
- This spec, committed under `docs/superpowers/specs/`.

## Constraints (every file)

Keep all logic, props, handlers, routes, test-ids, and accessibility attributes intact — classNames / inline-styles / copy-level markup and the new icon SVGs only. Existing tests assert behavior/text; where any assert a style/class, update the test expectation to match. Verify key routes render in the browser before finishing.

## Rollout (phased, commit per phase)

A. Design-system core (fonts, tokens, near-white, sharp radius, uppercase) — `layout.js`, `globals.css`, `theme.js`.
B. Sharp-corners sweep across components/pages.
C. Iconography — icon set + replace all emojis / `◯` / spinners.
D. Carousel rebuild.
E. Restructures — Filters, Profile, SwapRequests, SwapHistory, Notifications, Settings, Membership.
F. Verify (browser + `npm test`), final commit.
