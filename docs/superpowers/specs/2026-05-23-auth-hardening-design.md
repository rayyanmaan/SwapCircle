# Auth Hardening — Design (Revised)

This is the revised, opinionated design that supersedes `Documentation/auth-hardening-spec.md`. The original spec correctly identified several real problems but undersold the existing implementation, picked some choices that don't fit this project's infra, and missed a few important pieces (password reset, migration story, email-sending reality). This document records the decisions taken and the contract the implementation must meet.

## Goals

- The auth system is correct and stable: password hashing does not silently fail; email verification is a real verification, not a re-use of an access token; identifiers are normalized at the database level.
- The auth system is intuitive: one identifier field that accepts email or username; password requirements are visible and met live; a real password-reset path; clear, non-leaky errors.
- The session model resists token theft as much as it can on a SPA: refresh tokens live in `HttpOnly` `Secure` `SameSite=Lax` cookies (not `localStorage`); access tokens live in memory only; access tokens are short-lived and rotated by a refresh that rotates and revokes the prior refresh token.
- Failed logins and abusive registrations are rate-limited and lockable persistently across worker restarts.
- All of the above are covered by tests that exercise both happy paths and failure paths.

## Non-goals (deferred)

- **External audit-log sink.** No Sentry/Datadog/CloudWatch destination has been chosen. Structured `logging` with redacted fields is added at the auth boundary, but no transport layer beyond stdout is built. Picking a sink is a separate decision.
- **Redis-backed counters.** No Redis runs in `docker-compose.yml`. Counters live in MongoDB with a TTL index, which is the same correctness guarantee with zero new infra.
- **Argon2 migration of existing hashes.** Existing bcrypt hashes are verified-in-place. Only new hashes (and password changes) use the new algorithm.
- **Per-device session list UI.** The session metadata is recorded but no UI to view/revoke other sessions ships in this round.
- **Backup-codes / 2FA.** Out of scope.

## Decisions taken (with rationale)

| Area | Decision | Why |
|---|---|---|
| Password hash | `argon2-cffi` (Argon2id) for new hashes; existing bcrypt hashes still verify. | OWASP-recommended; no 72-byte trap; no passlib/bcrypt version drama (which is exactly the cause of the current test instability). |
| Login identifier | Single field `identifier` that accepts either email or username. Looks like an email (contains `@`) → resolve by `email_lower`; else by `username_lower`. | Lower friction. Disambiguation is deterministic. |
| Verification gate | **Hard block** — `/auth/login` returns `403 email_not_verified` with a resend hint until the address is verified. Existing users are flagged `email_verified: True` by migration so nobody is stranded. | Cleaner security boundary; less branching in client logic; safe because migration grandfathers existing users. |
| Verification token | 32-byte URL-safe random, stored as SHA-256 hash on the user document (`email_verification_hash`, `email_verification_expires_at`), single-use, 24-hour TTL, separate from JWT entirely. | Cannot collide with access tokens; cheap to rotate; one-row migration. |
| Refresh token storage | `HttpOnly Secure SameSite=Lax` cookie scoped to `Path=/auth`. Body never returns the refresh token to the client. | Removes XSS exfiltration. Lax is sufficient because cross-site POSTs from another origin are already blocked by CORS; the cookie is only meaningful to `/auth/refresh` and `/auth/logout`. |
| Access token storage | Frontend keeps the access token in a module-scoped variable (in memory). Restored on page load by calling `/auth/refresh`. Never in `localStorage`. | The dominant SPA threat is XSS; in-memory tokens are unreachable from JS executing in unrelated DOM contexts and are gone on reload. |
| CSRF strategy | Cookie has `SameSite=Lax`. The refresh endpoint is the only cookie-authenticated endpoint, and it is a `POST` with a JSON `Content-Type`, which forces a CORS preflight; cross-origin attackers cannot satisfy that without an `Access-Control-Allow-Origin` from us. No additional CSRF token is added. | Adequate for this app's threat model given SameSite + CORS allow-list. Documented so a later move to per-request CSRF tokens is trivial. |
| Rate-limit & lockout store | MongoDB collection `auth_rate_limits` with a TTL index on `expires_at`. Same shape of API as the in-memory helpers. | Persistent across restarts and shared across workers; no new infra. |
| Password policy | min 12, max 128, must contain at least one of: uppercase, lowercase, digit, symbol. Must not equal/contain (case-insensitive) the user's email-local-part or username. Must not appear in an embedded common-password set (~10k entries from SecLists rockyou-top10k). Enforced server-side; client mirrors exactly the same checks for live feedback. | Matches the existing UI claim, fixes the current "<6" bug in the modal, adds two genuinely useful signals (similarity + common-list) without dragging in `zxcvbn`. |
| Email sending in dev | Verification & reset emails go through a `dispatch_email` helper. If `EMAIL_PROVIDER=smtp` and credentials are set, send via SMTP; otherwise log the link to stdout AND return it inside a dev-only field on the response (`dev_link`) gated by `settings.environment != "production"`. | The current `email_service.py` has placeholder credentials and cannot send anything. Without this, the verification flow is untestable locally. The `dev_link` is never returned in prod. |
| Audit logs | Single `logging` logger `swapcircle.auth` with structured `extra={...}` fields. Sensitive fields (password, refresh token, verification token) never reach the logger; emails are hashed before logging. | Gives us the structured surface the spec asks for without committing to a destination yet. |

## Migration plan

A migration script (`Backend/scripts/migrate_auth_2026_05.py`, idempotent) does the following, in order:

1. Backfill `email_lower` and `username_lower` for any user document missing them.
2. Build the unique sparse indexes on those fields (`ensure_user_indexes` already does this; the script just calls it).
3. Set `email_verified: True` for every user that was created before this migration runs, so the new hard-block does not lock anyone out. New registrations after this point start `email_verified: False`.
4. Verify no duplicate `email_lower` or `username_lower` exist; if any do, write them to `auth_migration_conflicts.json` and abort before index creation so the operator can resolve manually.

Running the migration is part of the deploy step; the index creation is also called from app startup so dev environments self-heal.

## Backend contract

### Endpoints

| Method | Path | Auth | Body / cookies | Response |
|---|---|---|---|---|
| `POST` | `/auth/register` | none | `{email, username, password, full_name?}` | `201` `{user, access_token, token_type, dev_verification_link?}` + sets refresh cookie. Sends verification email. |
| `POST` | `/auth/login` | none | `{identifier, password}` | `200` `{user, access_token, token_type}` + sets refresh cookie. `403 email_not_verified` if user is unverified. `401 invalid_credentials` otherwise. `429` on rate-limit or lockout. |
| `POST` | `/auth/refresh` | refresh cookie | none | `200` `{access_token, token_type}` + sets new refresh cookie. `401` if cookie missing/invalid/revoked. Always rotates. |
| `POST` | `/auth/logout` | refresh cookie (optional) | none | `200` `{ok:true}` + clears refresh cookie. Revokes the presented refresh token if present. |
| `GET` | `/auth/me` | Bearer access token | none | `200` user object. `401` if missing/invalid/expired. |
| `POST` | `/auth/verify-email` | none | `{token}` | `200 {ok:true}` on first use; `400 invalid_or_expired_token` otherwise. |
| `POST` | `/auth/verify-email/resend` | none (rate-limited by email) | `{email}` | Always `200 {ok:true, dev_verification_link?}` even on unknown email (no enumeration). Sends a fresh token if and only if an unverified user exists. `dev_verification_link` only appears outside production. |
| `POST` | `/auth/password-reset/request` | none (rate-limited) | `{email}` | Always `200 {ok:true}`. Sends reset link if account exists. |
| `POST` | `/auth/password-reset/confirm` | none | `{token, new_password}` | `200 {ok:true}` and revokes all the user's existing refresh tokens. `400` for invalid/expired token or weak password. |

The legacy `POST /auth/verify/{token}` endpoint is removed (and its tests updated). It was the broken one.

### Cookie

```
Set-Cookie: sc_refresh=<jwt>; HttpOnly; Secure; SameSite=Lax; Path=/auth; Max-Age=<refresh_ttl_seconds>
```

In `environment=development`, `Secure` is dropped so the cookie works over `http://localhost`. The helper that builds the cookie reads `settings.environment`. No `Domain=` attribute is set, so the cookie is bound to the exact host that issued it (the API host). If frontend and API are on different subdomains in production (`app.example.com` vs `api.example.com`), the operator sets `AUTH_COOKIE_DOMAIN=example.com` to widen the scope; this is read from `settings`.

### Model additions

User document gains:

- `email_verification_hash: str | None`
- `email_verification_expires_at: datetime | None`
- `password_reset_hash: str | None`
- `password_reset_expires_at: datetime | None`
- `password_updated_at: datetime`
- `failed_login_count: int` (advisory; the persistent counter is in `auth_rate_limits`)
- `locked_until: datetime | None` (advisory; same)
- `last_login_at: datetime | None`

These never appear in `UserOut`. They are stripped when the user is serialized for any response.

### `auth_rate_limits` collection

One document per `(scope, key)` pair, where `scope` ∈ `{"login_ip", "login_id", "register_ip", "verify_resend", "reset_request"}`:

```json
{
  "_id": "...",
  "scope": "login_id",
  "key": "u@x.com:1.2.3.4",
  "attempts": [<unix_ts>, ...],
  "locked_until": "<datetime|null>",
  "expires_at": "<datetime>"
}
```

A TTL index on `expires_at` lets Mongo clean up cold entries. The helper API stays the same shape as the existing `check_rate_limit` / `is_login_locked` / `record_failed_login` / `clear_failed_logins` so call-sites need minimal change.

### Password hashing

```
algorithm marker in `salt` field:
  "argon2"          -> argon2id, current
  "bcrypt"          -> legacy plain bcrypt
  "bcrypt_sha256"   -> legacy bcrypt(sha256(pw))
```

`hash_password(pw) -> (marker, hash)` always returns `("argon2", argon2id_hash(pw))`.

`verify_password(pw, marker, stored_hash)` branches on the marker:
- `argon2` → `PasswordHasher.verify`
- `bcrypt` / `bcrypt_sha256` → existing path (we keep the prehash for safety)

A successful login with a legacy marker triggers a one-time **in-place rehash** to argon2id. This drains the bcrypt population over time without forcing a password reset.

`PasswordHasher` is constructed once at module import with sensible Argon2id params (memory ≈ 64 MiB, time_cost 3, parallelism 4) — these are tunable in `settings`.

### Validation

`validate_password_strength(password, *, email=None, username=None) -> str | None` returns a user-facing error string or `None`. The same rules are mirrored on the client.

Rules:
1. length in `[12, 128]`
2. contains at least one of each: upper, lower, digit, symbol
3. case-insensitive substring check: must not contain `email.split('@')[0]` (if provided, length ≥ 4) or `username` (if provided, length ≥ 4)
4. must not appear in `common_passwords.txt` (the embedded list, loaded lazily into a `frozenset`)

## Frontend contract

### Token handling

- `Frontend/src/services/authToken.js` (new): exports `getAccessToken()`, `setAccessToken(t)`, `clearAccessToken()`, an in-memory variable plus a tiny `BroadcastChannel('sc-auth')` to keep tokens consistent across tabs in the same browser session. No `localStorage`.
- `Frontend/src/services/api.js`: stops reading or writing tokens to `localStorage`. All requests go through `apiRequest` which:
  - includes `credentials: 'include'` (so the refresh cookie is sent on `/auth/*`)
  - attaches `Authorization: Bearer <access>` from `getAccessToken()` when present
  - on a 401 from a non-auth endpoint, calls `/auth/refresh` once; if that succeeds, retries; if it fails, clears auth state and rejects with `SessionExpired`.

### AuthContext

- On mount, calls `/auth/refresh` once. If it 200s, fetches `/auth/me`; if it 401s, the user is unauthenticated (no error toast).
- `login(identifier, password)` calls `/auth/login`, stores the returned access token in memory, calls `/auth/me`, sets `user`.
- `register(...)` calls `/auth/register`. The response either signs the user in (legacy behavior) **or** returns a "verify your email" state; given the hard-block decision, the registered user is *not* logged in until verification — the modal flips to a "Check your email" panel.
- `logout()` calls `/auth/logout`, clears access token in memory.
- A 401-rejected `apiRequest` triggers a context-wide `signOut()` so all consumers update.

### Auth modal (UX redesign)

Two-panel modal with calm, deliberate visuals:

- **Tab switch** at top: "Log in" / "Sign up" — segmented control, not a hyperlink in body text.
- **Login form**: one field `identifier` (label: "Email or username"), one field `password`, "Forgot password?" link below.
- **Signup form**: `email`, `username` (with `@` prefix styling), `password`, `confirm password`, optional `full name`. Live policy checklist next to the password field shows each rule with a checkmark/cross as the user types. Strength meter is a single horizontal bar (4 segments: weak/fair/good/strong) driven by how many rules pass + length bonus.
- **Submit button**: full-width primary, disabled while in flight, shows a small spinner.
- **Error banner**: appears above the form fields, accessible via `role="alert"`, dismissable on next input change.
- **Verify panel**: replaces the form after a successful signup. Shows the email used and a "Resend verification email" button (rate-limited; shows a 60-second countdown after each press).
- **Password-reset panels**: "Request reset" (single email field, single confirmation panel) and "Set new password" (token from query string, two password fields with the same live checklist).

A separate full-page route `Frontend/src/app/auth/reset/page.js` handles the link target for password reset, because clicking a link from email lands the user outside the modal context.

The new visual language reuses existing tokens (`text-swapcircle-blue`, `input-swapcircle`, `btn-primary`) — no new design system. The shift is in layout and microcopy, not palette.

### Microcopy

| Surface | Copy |
|---|---|
| Login wrong creds | `That email or username and password don't match.` |
| Login unverified | `Please verify your email first. We sent a link to <email>. Resend?` |
| Signup duplicate email | `That email is already registered. Try logging in instead.` |
| Signup duplicate username | `That username is taken. Try another.` |
| Password mismatch | `Passwords don't match.` |
| Generic 5xx | `Something went wrong on our side. Please try again in a moment.` |
| Locked | `Too many attempts. Try again in <minutes> minutes.` |

No copy that reveals account existence on the login path (the spec was right about this).

## Test plan

The implementation is not complete until the following tests exist and pass.

### Backend unit

- `hash_password` returns argon2 marker; `verify_password` works for argon2.
- `verify_password` still works for `bcrypt` and `bcrypt_sha256` markers (regression).
- A login with a legacy hash triggers an in-place rehash to argon2.
- Long UTF-8 (>72 bytes) password hashes and verifies.
- Password policy rejects: short, missing class, contains username (≥4 chars), contains email-local (≥4 chars), in common list.
- Password policy accepts a strong passphrase with all classes.
- Login identifier: resolves "name@x.com" by `email_lower`, "alice" by `username_lower`.
- Login lockout activates after the configured failures and clears after the window.
- Refresh validation fails if the row is `revoked: True` or `expires_at` is past.
- Refresh rotation: the old token is revoked and a new one is issued atomically.
- `auth_rate_limits` TTL document is created and updated.
- Verification token: invalid/expired/already-used/match all behave correctly.
- Authorization helper rejects non-Bearer, malformed, wrong-type, expired.

### Backend integration (FastAPI TestClient)

- `POST /auth/register` returns 201, sets `sc_refresh` cookie, returns `access_token` in body.
- `POST /auth/login` with unverified user returns 403 `email_not_verified`.
- `POST /auth/login` with verified user returns 200, sets cookie, returns access token.
- `POST /auth/refresh` rotates the cookie and returns a new access token; the prior cookie value is rejected after rotation.
- `POST /auth/logout` clears the cookie and revokes the row.
- `GET /auth/me` requires a valid access token.
- `POST /auth/verify-email` accepts the dedicated token and rejects access tokens.
- `POST /auth/password-reset/request` always returns 200 regardless of whether the email exists.
- `POST /auth/password-reset/confirm` rotates the password and revokes existing refresh tokens.

### Frontend (Jest / RTL)

- AuthModal: signup form requires matching passwords, shows live policy checklist, disables submit during flight.
- AuthModal: login field is labeled "Email or username" and accepts both.
- AuthModal: after registration, the verify panel is shown with the user's email and a resend button that disables for 60s after press.
- AuthContext: on mount, attempts `/auth/refresh`; on success calls `/auth/me`; on failure stays unauthenticated.
- AuthContext: a 401 from a downstream API call triggers `signOut()` after refresh fails.
- AuthContext: logout clears the in-memory token and calls `/auth/logout`.
- API layer: no token reads or writes to `localStorage`.
- Password-reset page renders, submits, and shows a success state.

### Security regression

- No password appears anywhere in the test logs.
- No refresh token appears in the test logs.
- The dev verification link is **not** present when `environment=production`.

## Suggested implementation order

The plan executes in five slices, each independently shippable and verifiable:

1. **Stabilize hashing.** Add `argon2-cffi`, rewrite `hash_password` / `verify_password`, keep bcrypt verify, write hashing tests, fix `bcrypt==4.0.1` pin (we keep it for verify-path only).
2. **Persistent rate limit + identifier login + dedicated verification token.** Touches `auth_service`, `auth_routes`, adds the new collection, rewrites tests.
3. **Cookie sessions.** Replace refresh-token-in-body with the cookie helper, update `/auth/refresh`, `/auth/logout`, the frontend `api.js`, and `AuthContext`. Migration step: existing localStorage tokens are simply ignored — affected users are signed out and asked to log back in.
4. **Password reset + email dispatch helper + verify-resend.** Touches `auth_routes`, adds `email_dispatch.py`, adds the two new pages on the frontend.
5. **AuthModal redesign + microcopy + tests + a11y polish.** Last because it's the part that benefits most from the other slices being stable.

Each slice ends with all relevant tests green before the next begins. The original `Documentation/auth-hardening-spec.md` is replaced with a one-page summary pointing to this design.
