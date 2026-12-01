# Credit Model & Membership Tiers — Implementation Notes

A walkthrough of every file touched and why, mapped to the spec.

---

## New files

### `Backend/config_defaults/credit_config.py` (new)

Single source of truth for the credit economy and tier system. Holds:

- **Credit peg** (`CREDIT_PEG_USD = 2.0`)
- **Earn rates** (`CREDITS_PER_UPLOAD`, `CREDITS_PER_COMPLETED_SWAP`)
- **Listing bands** (`CREDIT_LISTING_MIN/MAX = 1/15`, `MONEY_LISTING_MIN/MAX = 1/75`)
- **Listing types** (`credits`, `money`, `both`) and `CASH_LISTING_TYPES`
- **`MEMBERSHIP_TIERS`** dict (Swapper / Curator / Circle) with `listing_cap`, `monthly_swap_request_cap`, `monthly_bonus_credits`, `can_list_for_money`, and `price_usd`
- **`CREDIT_PACKS`** dict (small/medium/large)
- Helpers: `get_tier(id)` (falls back to Swapper for unknown values) and `get_pack(id)`

Why a new file: every other module reads from one place; future tweaks (raising a cap, adjusting a price) live in one spot.

### `Backend/routes/membership_routes.py` (new)

Tier management endpoints, mounted at `/membership`:

- `GET /membership/tiers` — public catalog of all three tiers
- `GET /membership/me` — current user's tier + balance; **drips the monthly bonus credits** lazily here (first call each calendar month for paid tiers triggers the grant)
- `POST /membership/upgrade` — body `{tier: "curator"|"circle"}`, flips the flag and immediately grants that month's bonus
- `POST /membership/cancel` — drops back to `swapper`

Payment processing is intentionally outside this module — the upgrade endpoint is what the client (or a payment-provider webhook) calls after a successful charge.

The monthly-bonus grant uses a `membership_bonus_last_granted` field on the user (formatted `YYYY-MM`) so we don't double-grant in the same month.

---

## Backend — modified files

### `Backend/utils/constants.py`

Added three transaction types so the credit ledger can distinguish where credits came from:

- `TRANSACTION_TYPE_TOPUP` — paid pack purchase
- `TRANSACTION_TYPE_MEMBERSHIP_BONUS` — monthly tier drip
- `TRANSACTION_TYPE_TIER_UPGRADE` — reserved for future use

### `Backend/services/credit_service.py`

The balance-aggregation pipeline (`get_user_balance`) sums transactions by type; only "additive" types add to balance, everything else subtracts. Added `TRANSACTION_TYPE_TOPUP` and `TRANSACTION_TYPE_MEMBERSHIP_BONUS` to that additive list so they don't accidentally count as deductions.

### `Backend/services/swap_service.py`

Added `get_monthly_requests_count_for_user(user_id)` — counts every swap request the user created since the start of the current calendar month. Used by the swap route to enforce the Swapper tier's 10/month cap.

### `Backend/models/user_model.py`

Added two fields to user documents and the `UserOut`/`UserUpdate` schemas:

- `membership_tier` (default `"swapper"`)
- `membership_bonus_last_granted` (the `YYYY-MM` key for idempotent monthly drip)

### `Backend/models/item_model.py`

Added listing-type and money-price fields plus pydantic validators for the price bands:

- `listing_type: str` (`"credits"` | `"money"` | `"both"`, default `"credits"`)
- `money_price: Optional[float]`
- Validators enforce **credits 1–15** and **money $1–$75** at the model level, and require the right field for each listing type (credits-only ignores `money_price`, money-only ignores `credits`, "both" requires both)

### `Backend/routes/credit_routes.py`

Added two endpoints alongside the existing `/balance`, `/add`, `/deduct`, `/transactions`:

- `GET /credits/packs` — lists the three top-up packs
- `POST /credits/topup` — body `{pack_id: "small"|"medium"|"large"}`, calls `credit_service.add_credits` with the configured pack size and a `TRANSACTION_TYPE_TOPUP` audit row

### `Backend/routes/item_routes.py`

`create_item` now enforces two tier rules at upload time:

1. **Cash-listing gate** — if `listing_type` ∈ {`money`, `both`} and the user's tier doesn't have `can_list_for_money`, returns **403** with a Circle-tier message.
2. **Listing cap** — counts the user's items in `available` / `pending` / `locked` status; if `>= tier.listing_cap`, returns **403**. Unlimited (`None`) skips the check.

`update_item` gates `listing_type` changes the same way — switching a listing to a cash type requires Circle. Switching back to `credits` clears `money_price`.

Stored items now carry `listing_type` and `money_price` fields. The upload-reward amount switched from a hard-coded `1.0` to `CREDITS_PER_UPLOAD` from the config.

`get_user_by_id` was hoisted to a module-level import so tests can patch it.

### `Backend/routes/swap_routes.py`

Replaced the old "pending requests ≤ floor(credits)" gate with a **tier-based monthly swap-request cap** — Swapper gets 10 / month, Curator and Circle get unlimited. The unused `math` import was removed and `get_tier`/`UNLIMITED` are now imported from `credit_config`. Affordability check (user has enough credits to cover the listing's credit price) is unchanged.

### `Backend/main.py`

Registered the new `membership_router` (the only line wired in).

---

## Frontend — modified files

### `Frontend/src/config/constants.js`

Mirrored the backend's credit/tier config on the client side: peg, earn rates, listing bands, `LISTING_TYPE_*`, `MEMBERSHIP_TIERS` (with the same caps/perks), and `CREDIT_PACKS`. Includes a `getTier(id)` helper that falls back to Swapper.

### `Frontend/src/services/api.js`

Two new API clients:

- `creditsAPI` — `getBalance`, `getTransactions`, `listPacks`, `purchasePack(packId)`
- `membershipAPI` — `listTiers`, `getMine`, `upgrade(tier)`, `cancel`

`itemsAPI.createItem` now forwards `listing_type` and `money_price` in the multipart `item` payload.

### `Frontend/src/components/UploadForm.js`

Listing UI now matches the spec:

- New **"How can buyers pay?"** selector — Credits / Cash / Credits or cash. The two cash options are disabled (greyed out, "Circle only") unless `user.membership_tier === "circle"`.
- **Credit price** input — number input bounded to `CREDIT_LISTING_MIN..CREDIT_LISTING_MAX` (1–15), shown for credits-only and "both" listings.
- **Cash price** input — number input bounded to `$1–$75`, shown for money-only and "both" listings.
- Client-side validation enforces both bands and blocks cash listings for non-Circle users with a clear message.
- Submit payload sends `listing_type`, `credits`, and `money_price` (each one nulled out when not applicable).

---

## Tests

- All 59 tests in the credit / swap / item / membership suites pass.
- `tests/test_item_routes_comprehensive.py::TestCreateItem` updated to mock the two new dependencies in `create_item` (`get_user_by_id` and `storage_service.list_items`).
- Two pre-existing failures in `tests/test_auth_password_length.py` were already failing on `main` (unrelated to this work — they're about bcrypt markers).

---

## New endpoints summary

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/credits/packs` | List the three top-up packs |
| `POST` | `/credits/topup` | Buy a pack and credit the user |
| `GET` | `/membership/tiers` | Catalog of Swapper/Curator/Circle |
| `GET` | `/membership/me` | Current user's tier + drips monthly bonus |
| `POST` | `/membership/upgrade` | Move to Curator or Circle |
| `POST` | `/membership/cancel` | Drop back to Swapper |

---

## Quick reference — values in code

| Spec value | Where it lives |
|---|---|
| Credit peg ≈ $2 | `CREDIT_PEG_USD` |
| 1 credit/upload, 1 credit/swap | `CREDITS_PER_UPLOAD`, `CREDITS_PER_COMPLETED_SWAP` |
| Credits 1–15 | `CREDIT_LISTING_MIN`, `CREDIT_LISTING_MAX` |
| Money $1–$75 | `MONEY_LISTING_MIN`, `MONEY_LISTING_MAX` |
| Packs 5/$7.99, 15/$21.99, 30/$39.99 | `CREDIT_PACKS` |
| Swapper: 10 listings, 10 swaps/mo, $0 | `MEMBERSHIP_TIERS["swapper"]` |
| Curator: 25 listings, ∞ swaps, +3 cr/mo, $5.99 | `MEMBERSHIP_TIERS["curator"]` |
| Circle: ∞ listings, ∞ swaps, +6 cr/mo, $11.99, cash listings | `MEMBERSHIP_TIERS["circle"]` |

Both Backend (`Backend/config_defaults/credit_config.py`) and Frontend (`Frontend/src/config/constants.js`) read from these — change one, change the other.
