# Authentication Hardening Spec for SwapCircle

This document describes how to turn the current authentication flow into a robust, production-grade system that is secure, intuitive, and consistent across backend and frontend.

It is written as an implementation brief for a stronger coding agent. The goal is not to force one exact library choice everywhere, but to define the security properties, data model, route behavior, and test coverage that must exist before the work can be considered complete.

## Executive Summary

The current auth system already has a basic shape, but it is not yet robust enough for production use.

The main problems are:

- Password handling is split between frontend and backend, and the rules do not match.
- Login only accepts email, which is less intuitive than a single identifier field that accepts email or username.
- Email verification currently uses an access token path, which is not a safe verification design.
- Refresh tokens are stored server-side, but the session model is still incomplete.
- Rate limiting and lockout are in-memory only, so they are fragile across restarts and multiple workers.
- Tokens are still persisted in browser `localStorage`, which is weaker than an HttpOnly cookie-based session design.
- The current test coverage is incomplete for the security behaviors that matter most.

The recommended target is:

- Strong password hashing with a modern password hashing scheme.
- Normalized unique usernames and emails with database-level uniqueness.
- Login using one identifier field that accepts either email or username.
- Proper email verification tokens that are separate from access tokens.
- Refresh-token rotation with revocation and session tracking.
- Persistent rate limiting and lockout.
- Structured auth auditing with redaction of secrets.
- Frontend validation that mirrors backend rules exactly.
- Tests that cover happy paths, edge cases, lockout behavior, rotation behavior, and token misuse.

## Current State Summary

Relevant files in the current codebase:

- [Backend/routes/auth_routes.py](../Backend/routes/auth_routes.py)
- [Backend/services/auth_service.py](../Backend/services/auth_service.py)
- [Backend/services/user_service.py](../Backend/services/user_service.py)
- [Backend/models/user_model.py](../Backend/models/user_model.py)
- [Backend/tests/test_auth_routes_comprehensive.py](../Backend/tests/test_auth_routes_comprehensive.py)
- [Backend/tests/test_auth_password_length.py](../Backend/tests/test_auth_password_length.py)
- [Frontend/src/components/AuthModal.js](../Frontend/src/components/AuthModal.js)
- [Frontend/src/contexts/AuthContext.js](../Frontend/src/contexts/AuthContext.js)
- [Frontend/src/services/api.js](../Frontend/src/services/api.js)
- [Frontend/src/components/AuthModal.test.js](../Frontend/src/components/AuthModal.test.js)
- [Frontend/src/contexts/AuthContext.test.js](../Frontend/src/contexts/AuthContext.test.js)

Observed behaviors from the current implementation and tests:

- `Backend/services/auth_service.py` already contains password hashing, refresh token persistence, refresh token validation, rate limiting, and request authorization helpers.
- `Backend/routes/auth_routes.py` already supports register, login, me, email verification, refresh, and logout.
- `Backend/services/user_service.py` already normalizes emails and usernames into lower-case fields and creates uniqueness indexes.
- `Frontend/src/components/AuthModal.js` already has a register/login modal with confirmation and basic validation.
- `Frontend/src/contexts/AuthContext.js` already stores auth state and wraps the API.

Test results from the current environment:

- Frontend auth tests pass, but the logout test produces a React `act(...)` warning.
- Backend auth route tests mostly pass, but the password hashing tests fail in the current Python environment because the installed bcrypt/passlib combination cannot hash even a regular password through the current path.

That last point matters: it means the current password subsystem is not stable enough to be the foundation for a hardened auth implementation.

## Design Goals

The target auth system should be:

1. Secure by default.
2. Intuitive for new users.
3. Consistent between frontend and backend.
4. Resistant to brute force, credential stuffing, replay, and token theft.
5. Easy to test and easy to reason about.
6. Compatible with the existing app structure without forcing unnecessary redesign.

## Required User Experience

The auth UX should follow these rules:

- Registration requires email, username, password, confirm password, and optional full name.
- Login should accept a single identifier field that can be either email or username, plus password.
- Password confirmation must be required on registration only.
- Password rules must be shown clearly in the UI before submission.
- Error messages must be specific enough for the user to correct input, but not so specific that they leak security-sensitive detail.
- The UI should show whether an account needs email verification and should offer a clear next step.

For the visual design, the auth modal should stay aligned with the current product language, but it should feel deliberate and trustworthy: concise labels, strong contrast, clear error states, and no ambiguity about what each field does.

## Target Backend Architecture

### 1. Canonical Auth Service Layer

The auth logic should be split into explicit responsibilities:

- Password hashing and verification.
- Token generation and validation.
- Session storage and revocation.
- Login lockout and abuse protection.
- Email verification token handling.
- Audit logging.

If Claude decides to keep everything inside `auth_service.py`, that is acceptable for a first pass. If it splits the service into smaller modules, that is also acceptable, provided the public route behavior stays stable.

Recommended file targets:

- [Backend/services/auth_service.py](../Backend/services/auth_service.py)
- [Backend/routes/auth_routes.py](../Backend/routes/auth_routes.py)
- [Backend/services/user_service.py](../Backend/services/user_service.py)
- [Backend/models/user_model.py](../Backend/models/user_model.py)
- [Backend/config_defaults/settings.py](../Backend/config_defaults/settings.py)

### 2. Password Hashing

The password system must satisfy all of the following:

- Use a modern password hashing scheme suitable for web authentication.
- Never store plain-text passwords.
- Never log passwords.
- Never compare passwords with plain string checks.
- Support long UTF-8 passwords safely.
- Avoid the 72-byte bcrypt trap unless the implementation explicitly pre-hashes before bcrypt.

Recommended approach:

- Prefer Argon2id if the dependency and deployment environment support it cleanly.
- If Claude keeps bcrypt, it must use a safe pre-hash strategy and add regression tests for long UTF-8 passwords.
- The hashing choice should be centralized so backend and tests do not drift.

Password policy recommendation:

- Minimum length: 12 characters.
- Maximum length: 128 or 256 characters.
- Allow passphrases; do not force awkward character composition if a better strength strategy is used.
- Reject common passwords.
- Reject passwords that are too similar to the email or username.
- Require confirm-password matching on registration.
- Make the backend the source of truth for the rules.

This is one area where Claude may choose the exact policy implementation. The non-negotiable requirement is that the frontend and backend must enforce the same policy and the tests must prove it.

### 3. Username and Email Normalization

The system should treat usernames and emails as canonical, normalized identifiers:

- Trim whitespace.
- Lower-case emails for comparison and storage in a dedicated normalized field.
- Normalize usernames for uniqueness comparison.
- Preserve the user-facing display version where useful, but never rely on display text for identity checks.
- Enforce uniqueness with database indexes, not just route-level checks.

Recommended data fields on the user document:

- `email`
- `email_lower`
- `username`
- `username_lower`
- `password_hash`
- `password_algorithm` or equivalent marker if needed
- `password_updated_at`
- `email_verified`
- `email_verified_at`
- `failed_login_count`
- `locked_until`
- `last_login_at`
- `created_at`
- `updated_at`

### 4. Login Identifier

Login should accept one identifier field instead of forcing the user to decide whether to type email or username in separate flows.

Recommended behavior:

- If the input looks like an email, resolve by email.
- Otherwise, resolve by username.
- If both could theoretically match, prefer a deterministic rule and document it.
- Always respond with a generic invalid-credentials message on failure.

This makes the system more intuitive and reduces user friction without weakening security.

### 5. Email Verification

The current `/auth/verify/{token}` flow should not reuse access tokens as email verification proof.

Recommended design:

- Generate a dedicated verification token when the account is created.
- Store only a hash of the token server-side.
- Set an expiration time.
- Send the user a verification link by email.
- Mark the account verified only when the verification token is validated.
- Invalidate the token immediately after successful verification.

Optional product decision for Claude:

- Block login until the email is verified.
- Or allow login but restrict sensitive actions until verification is complete.

Either option is acceptable if it is implemented consistently and clearly communicated in the UI.

### 6. Session and Refresh Token Handling

Refresh-token handling needs to be more robust than the current basic storage model.

Required behavior:

- Issue short-lived access tokens.
- Issue longer-lived refresh tokens.
- Store refresh tokens only in hashed form.
- Rotate refresh tokens on use.
- Revoke the old refresh token when a new one is minted.
- Track token expiry and revocation.
- Support logout by revoking the active session.
- Support global logout if the product wants it.

Recommended additional session metadata:

- `session_id`
- `user_id`
- `token_hash`
- `created_at`
- `expires_at`
- `revoked_at`
- `last_used_at`
- `ip_created_from`
- `user_agent`
- `device_label`

Best-practice target:

- Put refresh tokens in an HttpOnly, Secure, SameSite cookie.
- Keep access tokens short-lived.
- Avoid storing refresh tokens in `localStorage` if the app can support cookie-based sessions.

If Claude chooses not to migrate to cookies immediately, it should clearly document that choice as a known security tradeoff and keep the code ready for a later migration.

### 7. Rate Limiting and Lockout

The current in-memory counters are too fragile.

Required behavior:

- Rate limit registration, login, verification, refresh, and password-reset-style endpoints separately.
- Rate-limit by IP.
- Rate-limit by account identifier.
- Optionally rate-limit by IP + account pair.
- Implement a temporary lockout after repeated failed login attempts.
- Store the lockout state in a shared backend store if multiple workers or instances may run.

Recommended implementation options:

- Redis-based counters and locks.
- Database-backed counters if Redis is not available.
- In-memory counters only as a local-development fallback.

### 8. Audit Logging

The auth flow should emit structured audit events.

Required audit events:

- Registration attempt.
- Registration success.
- Registration failure.
- Login attempt.
- Login success.
- Login failure.
- Account lockout.
- Email verification attempt and result.
- Refresh token use.
- Refresh token rotation.
- Logout.
- Suspicious token validation failure.

Logging rules:

- Never log raw passwords.
- Never log raw refresh tokens.
- Never log private keys or JWT secrets.
- Redact email addresses or hash them in audit logs if appropriate for the environment.
- Use structured fields so logs can be filtered and searched.

### 9. Authorization Helpers

The helper that extracts a user ID from the `Authorization` header should remain strict and predictable.

Required behavior:

- Require the `Bearer` scheme.
- Reject malformed headers.
- Reject expired or invalid tokens.
- Reject tokens of the wrong type.
- Avoid accepting legacy token formats unless there is a strong migration reason and an expiry path.

If Claude keeps legacy-token support temporarily, it should explicitly mark it as a migration shim with a planned removal date.

## Required Frontend Architecture

### 1. Auth Modal

File target:

- [Frontend/src/components/AuthModal.js](../Frontend/src/components/AuthModal.js)

Required changes:

- Use the same password policy as the backend.
- Show password requirements clearly in the register form.
- Require confirm password only during registration.
- If login supports email or username, label the field accordingly.
- Keep errors concise and user-correctable.
- Disable the submit button while submitting.
- Clear stale errors when the mode changes.

Recommended UX refinement:

- Add a small password-strength meter or feedback line.
- Keep the form visually calm and trustworthy.

### 2. Auth Context

File target:

- [Frontend/src/contexts/AuthContext.js](../Frontend/src/contexts/AuthContext.js)

Required changes:

- Keep auth state synchronized with server truth.
- Handle refresh tokens and access-token renewal centrally.
- Do not assume success based only on local storage state.
- If a refresh fails, clear auth state and force the user to log in again.
- Ensure logout clears all local state and server-side refresh tokens.

### 3. API Layer

File target:

- [Frontend/src/services/api.js](../Frontend/src/services/api.js)

Required changes:

- Store token data in one place.
- If cookie-based refresh tokens are used, send credentials where needed.
- Handle expired access tokens by refreshing once before surfacing an error.
- Ensure no secrets are written to logs.

### 4. Frontend Error Copy

The copy shown to users should be specific enough to help, but not so specific that it leaks account state.

Good examples:

- “Invalid credentials.”
- “Password must be at least 12 characters and include…”
- “Please verify your email before continuing.”

Avoid:

- Revealing whether a specific email exists during login failures.
- Leaking token details.
- Showing backend stack traces.

## Concrete File-by-File Implementation Plan

This is the most likely implementation surface. Claude can reorganize it if needed, but these are the files it should inspect first.

### Backend

1. [Backend/services/auth_service.py](../Backend/services/auth_service.py)

   - Replace or harden password hashing.
   - Add dedicated verification-token helpers.
   - Add session metadata helpers.
   - Keep refresh-token rotation and revocation in one place.
   - Replace in-memory counters with a backend-backed rate-limit store or a clean abstraction that can later switch stores.

2. [Backend/routes/auth_routes.py](../Backend/routes/auth_routes.py)

   - Change login to support email or username.
   - Make registration and login errors consistent.
   - Stop using access tokens for email verification.
   - Return a cleaner auth response shape if needed.
   - Add explicit handling for unverified accounts.

3. [Backend/services/user_service.py](../Backend/services/user_service.py)

   - Enforce normalized uniqueness at the database level.
   - Add indexes for any new auth-related fields.
   - Protect auth fields from accidental updates.
   - Add helpers for lookup by normalized email or username.

4. [Backend/models/user_model.py](../Backend/models/user_model.py)

   - Update request models for login and registration if the UI changes.
   - Add any auth-specific response model changes.
   - Keep the schema explicit and stable.

5. [Backend/config_defaults/settings.py](../Backend/config_defaults/settings.py)

   - Add password-policy settings.
   - Add rate-limit and lockout settings.
   - Add token TTL settings.
   - Add cookie/session settings if refresh tokens move to cookies.

6. [Backend/tests/](../Backend/tests)

   - Add security-focused tests listed below.

### Frontend

1. [Frontend/src/components/AuthModal.js](../Frontend/src/components/AuthModal.js)

   - Align field labels and password checks with backend policy.
   - Add confirmation logic and error rendering.

2. [Frontend/src/contexts/AuthContext.js](../Frontend/src/contexts/AuthContext.js)

   - Centralize login, register, refresh, and logout behavior.

3. [Frontend/src/services/api.js](../Frontend/src/services/api.js)

   - Make token storage/refresh behavior consistent with the backend session model.

4. [Frontend/src/components/AuthModal.test.js](../Frontend/src/components/AuthModal.test.js)

5. [Frontend/src/contexts/AuthContext.test.js](../Frontend/src/contexts/AuthContext.test.js)

## Security Test Plan

This is the most important part of the implementation. The auth system should not be considered complete until the following tests exist and pass.

### Backend Unit Tests

- Password hashing returns the correct marker for short and long UTF-8 passwords.
- Password verification works for the chosen algorithm.
- Password verification fails cleanly on wrong passwords.
- Passwords longer than the bcrypt limit do not crash hashing.
- Password policy rejects weak passwords.
- Password policy accepts strong passphrases.
- Email normalization is case-insensitive.
- Username normalization is case-insensitive.
- Duplicate email registration is rejected.
- Duplicate username registration is rejected.
- Login accepts email or username if that is the chosen UX.
- Login rejects malformed identifiers.
- Login lockout activates after repeated failures.
- Lockout expires after the configured window.
- Refresh token validation fails if revoked.
- Refresh token rotation revokes the old token and issues a new one.
- Email verification tokens cannot be reused.
- Authorization helper rejects wrong token types.
- Authorization helper rejects malformed headers.

### Backend Integration Tests

- Register returns the expected response shape.
- Login returns access and refresh tokens.
- `/auth/me` rejects unauthenticated requests.
- `/auth/refresh` rejects invalid or revoked tokens.
- `/auth/logout` revokes the session.
- `/auth/verify/...` only accepts the dedicated verification token.

### Frontend Tests

- Register form enforces matching passwords.
- Register form shows password-policy guidance.
- Login field accepts the chosen identifier type.
- Login errors are shown clearly.
- AuthContext clears state after logout.
- AuthContext handles refresh failure.
- AuthModal submit button is disabled while submitting.

### Security Regression Tests

- No password appears in logs.
- No refresh token appears in logs.
- No stack trace appears in user-facing auth errors.
- Invalid tokens do not crash the app.
- Expired tokens are handled gracefully.

## Baseline Test Findings From This Repo

These are the important observations from the current test run.

1. `Backend/tests/test_auth_password_length.py` currently fails in this environment because the current bcrypt/passlib path cannot hash even a regular password reliably.
2. `Frontend/src/components/AuthModal.test.js` passes.
3. `Frontend/src/contexts/AuthContext.test.js` passes, but the test run emits a React `act(...)` warning when logout updates state.

Interpretation:

- The frontend auth surface is testable but still has test hygiene issues.
- The backend password implementation needs a stronger and more stable foundation before any larger auth hardening can be considered finished.

## What Claude Should Decide For Itself

The following areas are intentionally left open so a stronger implementation agent can make good engineering choices:

1. Exact password-hashing library choice, as long as it is secure and testable.
2. Whether login uses a single identifier field or a split email/username form, provided the final UX is clear and secure.
3. Whether verification is email-link only or email-link plus resend flow.
4. Whether lockout is implemented with Redis, MongoDB, or another shared store.
5. Whether tokens move fully to cookies in one pass or in a staged migration.
6. Whether auth helpers remain in one file or split into smaller modules.
7. Whether the auth response returns a minimal token payload or a richer session object.

The requirement is not the exact architecture. The requirement is that the final system meets the security, usability, and test coverage goals above.

## Suggested Implementation Order

If Claude implements this in phases, the safest order is:

1. Stabilize password hashing and password-policy validation.
2. Align frontend and backend validation.
3. Fix login identifier handling and unique normalization.
4. Introduce dedicated email verification tokens.
5. Harden refresh-token rotation and revocation.
6. Move rate limiting and lockout to shared storage.
7. Add audit logging.
8. Add the full security test matrix.
9. Tighten frontend copy and token handling.

## Acceptance Criteria

The implementation should be considered complete only when all of the following are true:

- Users can register with unique email and username.
- Users can log in with the intended identifier flow.
- Passwords are hashed with a secure, stable algorithm.
- Password confirmation and password rules are enforced consistently.
- Email verification uses a dedicated secure flow.
- Refresh tokens are revocable and rotated.
- Failed logins are rate-limited and can be locked out persistently.
- No secrets are logged.
- Frontend and backend validation match.
- The auth test suite covers the failure cases as well as the success cases.

## Final Recommendation

Do not treat the current auth system as production-ready.

The strongest path is to make auth a single, well-defined security boundary with one canonical source of truth for password policy, token policy, and identity normalization. The implementation can stay visually simple, but the internal security model should be much stricter than it is today.
