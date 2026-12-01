# SwapCircle

A campus clothes-swap platform. Students list clothes, earn **credits** for listing, and spend credits to claim items from others — no cash (except the top membership tier). Monorepo: **`Frontend/`** (Next.js) + **`Backend/`** (FastAPI + MongoDB).

## Run locally

**Backend** (FastAPI, port 8000) — must run from the `Backend/` directory:
```bash
cd Backend && uvicorn main:app --reload
```

**Frontend** (Next.js, port 3000):
```bash
cd Frontend && npm run dev        # Turbopack dev server
```

**Tests** (frontend, Jest):
```bash
cd Frontend && npm test           # jest --coverage
```

The frontend talks to the backend at `http://localhost:8000` (see `Frontend/src/services/api.js`). Auth is **cookie-based** (httpOnly access/refresh); login is hard-blocked until email is verified. In dev, registration returns a `dev_verification_link` in the response so you can verify without a real inbox.

## Stack

- **Frontend:** Next.js 16 (App Router, `src/app/`), React 19, **Tailwind CSS v4** (`@theme` tokens in `src/app/globals.css`), `next/font` for self-hosted + Google fonts. Client components (`'use client'`) for anything interactive.
- **Backend:** FastAPI, MongoDB (Motor/PyMongo), JWT/cookie auth. Routes in `Backend/routes/`, services in `Backend/services/`, models in `Backend/models/`.

## Frontend layout

- `src/app/` — routes/pages (`page.js`, `browse/`, `membership/`, `profile/`, `product/`, `auth/`, legal pages).
- `src/components/` — UI components (Header, Footer, ClothingCarousel, ListingCard, AuthModal, Profile, SwapRequests, SwapHistory, NotificationCenter, Settings, MembershipTiers, FilterSidebar, modals, toasts, …).
- `src/contexts/` — `AuthContext`, `NotificationContext`.
- `src/services/api.js` — all backend calls (+ `__mocks__/api.js` for tests).
- `src/utils/` — `itemParser`, `itemTransforms` (backend item → card/detail shapes).
- `src/config/constants.js` — membership tiers, credit packs, etc.
- `src/styles/theme.js` — JS mirror of the design tokens (keep in sync with `globals.css`).

## Design system — "Studio Mono" (current)

Sharp, minimal, **black-and-white on warm near-white**. Spec: `docs/superpowers/specs/2026-07-07-studio-mono-bw-redesign-design.md`. Rules for any new UI:

- **Type:** **Athena** (self-hosted, display/headings/hero — italic for the hero's rack text), **Geist** (complementary sans for body/UI), **Geist Mono** (labels/meta/data). Hierarchy from size + case + weight, never color.
- **Uppercase** for headlines, nav, buttons, and all micro-labels (size/condition/credits/timestamp/section kickers). Sentence case for body copy, item titles, and inputs.
- **Color:** monochrome. Ink `#141414` on paper `#FCFCF9` (near-white), surfaces `#FFFFFF`, hairlines `#E7E6E0`. The `accent` token is ink (not a hue) — **no blue, no decorative color.** One reserved aesthetic accent `--color-highlight` (terracotta) used only for the hero's "swap". Only muted **red** (`--err`) and **green** (`--ok`) for error/success states. **No emoji anywhere.**
- **Shape:** **square corners everywhere** (`rounded-none`). Depth from 1px `--line` borders and hairline grids, not shadows (a single faint float only for true overlays).
- **Icons:** one consistent line-icon set (inline SVG, ~1.4 stroke, `currentColor`). Never emoji; never the old empty-`◯` placeholder — use a contextual glyph.
- **Tokens** live in `globals.css` `@theme` and are mirrored in `theme.js` — change both together. Most components consume tokens via utility classes, so token edits propagate.

Keep the `public/swoocircle-logo.png` wordmark as the logo (do not recreate it in text).

## Conventions

- Frontend-only visual work must not change backend logic, API calls, routes, props, handlers, test-ids, or a11y attributes — only classNames / markup / icons. Existing Jest tests assert behavior/text; update a test only when markup legitimately changes what it queries.
- Commit on the working branch (not `main`); end commit messages with the Co-Authored-By trailer.
