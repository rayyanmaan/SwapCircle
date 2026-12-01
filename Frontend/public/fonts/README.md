# Fonts

Three-face system for the "Studio Mono" design:

- **Athena** (`AthenaDemo.ttf`) — display/section headings. Free *personal-use* demo (single
  weight); swap for a licensed build before production. Referenced via `--font-display`.
- **Aileron** (`Aileron-Light/Regular/SemiBold.otf`) — UI + body face. Public domain,
  Helvetica-like; used all-caps/airy for nav, buttons, labels, and card names. `--font-sans`.
- **Fraunces** (Google Fonts, loaded in `layout.js`) — the hero's curved italic headline only.
  OFL. `--font-fraunces`.

All wired in `src/app/layout.js`; tokens live in `src/app/globals.css` (`@theme`).
