# Payment Validation, Card Type Detection & Tier-Locked Features Design

**Date:** 2026-05-24  
**Status:** Design Phase  
**Scope:** Payment validation with Stripe placeholder, card type detection, tier-locked features UI, developer tier access, navigation fixes

---

## Overview

SwapCircle currently has a membership upgrade flow with basic client-side card validation. This design adds:

1. **Server-side payment validation** with Stripe placeholder architecture
2. **Card type detection** (Visa, Mastercard, Amex, Discover) with auto-adjusted CVV validation
3. **Tier-locked features** in the upload form with contextual upgrade modals
4. **Developer tier testing menu** for testing different tier capabilities
5. **Navigation fix** using browser history instead of hardcoded links

All changes are structured so real Stripe integration later is a simple provider swap.

---

## Section 1: Payment Validation Flow

### Architecture

**Frontend (UpgradeModal):**
- Keep existing form UI with enhanced card type detection
- Show card type icon/label as user types (Visa 💳, Mastercard, etc.)
- On submit: send `{cardholderName, cardNumber, expiryDate, cvv, tierId}` to backend `/api/membership/upgrade`

**Backend (new `payment_service.py`):**
- Create `PaymentService` abstract class with two implementations:
  - `MockPaymentProvider` (development, returns success for any valid card)
  - `StripePaymentProvider` (stub for future, raises "Not yet implemented")
- `PaymentService` methods:
  - `validate_card(card_number, expiry, cvv)` → returns `{valid, card_type, last_four, error_message}`
  - `process_payment(card_data, tier_id, user_id)` → returns `{success, transaction_id, message}`

**Validation Rules:**
- Card number: pass Luhn algorithm
- Expiry: must be future date (MM/YY format)
- CVV: 3-4 digits depending on card type
- Cardholder name: required, non-empty

**Response on success:**
```json
{
  "success": true,
  "card_type": "visa",
  "last_four": "4242",
  "transaction_id": "mock_txn_12345",
  "tier_id": "curator"
}
```

**Response on failure:**
```json
{
  "success": false,
  "error": "Card number failed validation (Luhn check)"
}
```

### Upgrade Flow

1. User clicks "Upgrade to [Tier]" → UpgradeModal opens
2. User fills card details, clicks submit
3. Frontend validates format (cardholder name, card number structure, expiry, CVV)
4. Frontend sends to POST `/api/membership/upgrade` with tier ID
5. Backend validates with `PaymentService.validate_card()`
6. On success: creates membership record, updates user tier, returns confirmation
7. Frontend shows success message, refreshes user context, closes modal
8. On failure: shows error message in modal, user can retry

---

## Section 2: Card Type Detection

### Card Detection Logic (Client-Side)

Detect card type based on card number prefix while user types:

| Card Type | First Digits | Length | CVV Digits |
|-----------|-------------|--------|-----------|
| Visa | 4 | 16 | 3 |
| Mastercard | 51-55, 2221-2720 | 16 | 3 |
| American Express | 34, 37 | 15 | 4 |
| Discover | 6011, 622126-622925, 65 | 16 | 3 |

### Implementation

**UpgradeModal.js changes:**
- Add function `detectCardType(cardNumber)` that returns card type string
- Add state `detectedCardType` that updates as user types
- Show card type badge next to card number input: `💳 Visa` (or just icon if space constrained)
- Dynamically set CVV maxLength based on detected type:
  - Amex: `maxLength="4"`, placeholder "1234"
  - Others: `maxLength="3"`, placeholder "123"
- If < 6 digits entered, don't show card type yet
- If unknown after 6 digits, show "Unknown card type" but allow submission (backend validates)

### Visual Treatment

Card type shows as user types, updates in real-time. Example:

```
Card Number
[4242 4242 4242 ] 💳 Visa

CVV
[123]  (auto-limited to 3 digits)
```

---

## Section 3: Tier-Locked Features in Upload Form

### Locked Features by Tier

- **List for money** → Requires Circle tier only
- **Priority listing** (shows higher in browse) → Requires Curator+ (Curator or Circle)
- (Add more as needed)

### Implementation in UploadForm.js

**For each locked feature:**

1. **Check access:**
   ```javascript
   const canListForMoney = user?.membership_tier === TIER_CIRCLE;
   const canPriority = [TIER_CURATOR, TIER_CIRCLE].includes(user?.membership_tier);
   ```

2. **Render locked feature (still clickable):**
   ```
   🔒 List for money (Circle only) [Click to upgrade]
   ```
   - Show lock icon + tier requirement
   - Clickable entire row/button
   - Not disabled — just visually locked

3. **On click, open upgrade modal:**
   - Show membership tiers modal
   - Highlight the required tier (e.g., Circle for "List for money")
   - Add contextual message: "Unlock this feature with Circle tier"

4. **After successful upgrade:**
   - Close modal, return to form
   - Refresh user context (tier updated)
   - Re-render form — feature is now unlocked and selectable

### Data Validation

**Backend (item_routes.py):**
- When user submits listing with `listing_type: "money"` or `priority: true`:
  - Validate user tier allows this feature
  - Reject if tier insufficient: `{error: "Money listings require Circle tier"}`
- This prevents client-side bypass

---

## Section 4: Developer Tier Access

### Hidden Dev Menu in Settings

**Visibility:**
- Only show in development mode (`process.env.NODE_ENV === 'development'`)
- Keyboard shortcut to toggle: `Ctrl+Shift+D` on settings page

**UI (small panel in settings):**
```
🔧 Dev Mode (Hidden)
Current Tier: Swapper [Curator] [Circle]
(Click a tier to switch for testing)
```

**Behavior:**
- Clicking a tier button temporarily sets `user.membership_tier` to that value
- Refreshes page to show new tier context
- Does NOT persist (clears on page reload)
- Only for local testing and development

**Implementation:**
- Add key listener in Settings page component
- Show/hide dev panel based on dev mode + keyboard combo
- Call `useAuth().setDevTier(tierId)` which temporarily updates context
- Context provides tier to all components during render

---

## Section 5: Navigation Fix

### Problem

Currently, "Back to Settings" link always goes to `/settings`, but users might have come from profile, edit profile, or elsewhere. Hardcoded links break back navigation.

### Solution

Replace hardcoded `Link` components with browser back button:

**Change in membership/page.js:**
```javascript
// Before:
<Link href="/settings">← Back to Settings</Link>

// After:
<button 
  onClick={() => router.back()}
  className="text-swapcircle-primary hover:opacity-70 transition-opacity mb-4 inline-block"
>
  ← Back
</button>
```

**Apply same pattern to:**
- Any page with a back link (profile pages, settings sub-pages, etc.)
- Use `router.back()` instead of hardcoded href

**Result:**
- Browser history determines where back goes
- Users see consistent back behavior
- Works from any entry point

---

## Section 6: Backend Structure

### New Files

**`Backend/services/payment_service.py`:**
```python
from abc import ABC, abstractmethod

class PaymentService(ABC):
    @abstractmethod
    def validate_card(self, card_number, expiry, cvv):
        """Returns {valid, card_type, last_four, error}"""
        pass
    
    @abstractmethod
    def process_payment(self, card_data, tier_id, user_id):
        """Returns {success, transaction_id, error}"""
        pass

class MockPaymentProvider(PaymentService):
    def validate_card(self, card_number, expiry, cvv):
        # Luhn check + format validation
        # Returns success for any valid card
        pass
    
    def process_payment(self, card_data, tier_id, user_id):
        # Returns mock transaction ID
        pass

class StripePaymentProvider(PaymentService):
    def validate_card(self, card_number, expiry, cvv):
        raise NotImplementedError("Stripe integration coming soon")
    
    def process_payment(self, card_data, tier_id, user_id):
        raise NotImplementedError("Stripe integration coming soon")
```

**Update `Backend/routes/membership_routes.py`:**
- Use `PaymentService` to validate cards
- Return validation errors with clear messages
- Create membership record on success

---

## Data Flow Diagram

```
User fills upgrade form
    ↓
Frontend: Detect card type, adjust CVV field
    ↓
User clicks "Upgrade"
    ↓
Frontend validates format (name, card, expiry, CVV)
    ↓
POST /api/membership/upgrade {card_data, tier_id}
    ↓
Backend: PaymentService.validate_card()
    ├─ Luhn check
    ├─ Expiry check
    └─ CVV check
    ↓
If valid: Create membership, return {success, tier, transaction_id}
If invalid: Return {error, message}
    ↓
Frontend: Show success/error message
    ↓
On success: Refresh user context, close modal
```

---

## Testing Strategy

**Unit Tests:**
- Luhn algorithm validation
- Card type detection (all types)
- CVV validation by card type
- Expiry date validation

**Integration Tests:**
- Full upgrade flow (frontend → backend → database)
- Tier-locked feature rejection (user without tier tries to list for money)
- Dev tier switching (verify tier changes in UI, reverts on reload)

**Manual Testing:**
- Use mock payment provider to test without Stripe
- Test with various card numbers (test cards provided by Stripe docs for reference)
- Verify card type detection in real-time
- Test tier upgrade from different pages, verify back button returns correctly
- Test dev mode switching between tiers

---

## Migration Path to Stripe

When ready to integrate Stripe:

1. Get Stripe API keys
2. Create `StripePaymentProvider` class implementing full validation
3. Update config to use `StripePaymentProvider` instead of `MockPaymentProvider`
4. Add webhook handler for payment events
5. No frontend changes needed (abstraction hides provider swap)

---

## Success Criteria

- ✓ Card validation happens server-side with Luhn algorithm
- ✓ Card type auto-detects and adjusts CVV field (3 or 4 digits)
- ✓ Tier-locked features show lock icon with tier requirement
- ✓ Clicking locked feature opens tier upgrade modal with context
- ✓ Dev mode accessible via keyboard shortcut, allows tier switching
- ✓ Back buttons use browser history, not hardcoded links
- ✓ Architecture ready for Stripe swap (no refactor needed later)
- ✓ All payment data validated server-side

---

## Open Questions / Future Work

- Additional tier-locked features (beyond "List for money" and "Priority")
- Subscription renewal logic (when tier expires, how to handle)
- Payment history / transaction logs for users
- Refund/downgrade flow
- Stripe webhook integration details (will be in Stripe implementation spec)
