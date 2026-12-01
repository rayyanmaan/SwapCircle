"""Payment validation service with provider abstraction.

Supports multiple payment providers (MockPaymentProvider for development,
StripePaymentProvider stub for future integration).
"""

from abc import ABC, abstractmethod
from datetime import datetime


class PaymentService(ABC):
    """Abstract payment service interface."""

    @abstractmethod
    def validate_card(self, card_number: str, expiry: str, cvv: str) -> dict:
        """Validate card details.

        Args:
            card_number: 16-digit card number (spaces optional)
            expiry: MM/YY format
            cvv: 3-4 digit code

        Returns:
            {
                "valid": bool,
                "card_type": str (visa, mastercard, amex, discover, unknown),
                "last_four": str (last 4 digits),
                "error": str or None
            }
        """
        pass

    @abstractmethod
    def process_payment(
        self, card_data: dict, tier_id: str, user_id: str
    ) -> dict:
        """Process payment and create transaction.

        Args:
            card_data: {cardNumber, expiryDate, cvv, cardholderName}
            tier_id: membership tier identifier
            user_id: user ID for the transaction

        Returns:
            {
                "success": bool,
                "transaction_id": str or None,
                "card_type": str or None,
                "last_four": str or None,
                "error": str or None
            }
        """
        pass


class MockPaymentProvider(PaymentService):
    """Mock payment provider for development and testing."""

    def _detect_card_type(self, card_number: str) -> str:
        """Detect card type from card number prefix."""
        digits = card_number.replace(" ", "")
        if not digits:
            return "unknown"

        # Visa: starts with 4, length 16
        if digits[0] == "4":
            return "visa"

        # Mastercard: 51-55 or 2221-2720, length 16
        if len(digits) >= 2:
            first_two = int(digits[:2])
            if 51 <= first_two <= 55:
                return "mastercard"
            if len(digits) >= 4:
                first_four = int(digits[:4])
                if 2221 <= first_four <= 2720:
                    return "mastercard"

        # American Express: 34, 37, length 15
        if len(digits) >= 2:
            first_two = int(digits[:2])
            if first_two in (34, 37):
                return "amex"

        # Discover: 6011, 622126-622925, 65, length 16
        if len(digits) >= 4:
            first_four = int(digits[:4])
            if first_four == 6011:
                return "discover"
            if 622126 <= first_four <= 622925:
                return "discover"
        if len(digits) >= 2:
            first_two = int(digits[:2])
            if first_two == 65:
                return "discover"

        return "unknown"

    def _luhn_check(self, card_number: str) -> bool:
        """Validate card number using Luhn algorithm."""
        digits = card_number.replace(" ", "")
        if not digits.isdigit():
            return False

        total = 0
        for i, digit in enumerate(reversed(digits)):
            d = int(digit)
            if i % 2 == 1:
                d *= 2
                if d > 9:
                    d -= 9
            total += d

        return total % 10 == 0

    def _validate_expiry(self, expiry: str) -> bool:
        """Validate expiry date is in future (MM/YY format)."""
        if not expiry or "/" not in expiry:
            return False

        parts = expiry.split("/")
        if len(parts) != 2:
            return False

        try:
            month = int(parts[0])
            year = int(parts[1])

            if not (1 <= month <= 12):
                return False

            now = datetime.now()
            current_year = now.year % 100
            current_month = now.month

            # Convert YY to full year (assume 20XX)
            full_year = 2000 + year

            # Check if expiry is in future
            if full_year < now.year:
                return False
            if full_year == now.year and month < current_month:
                return False

            return True
        except (ValueError, IndexError):
            return False

    def _validate_cvv(self, cvv: str, card_type: str) -> bool:
        """Validate CVV length based on card type."""
        if not cvv or not cvv.isdigit():
            return False

        # Amex: 4 digits, others: 3 digits
        if card_type == "amex":
            return len(cvv) == 4
        else:
            return len(cvv) == 3

    def validate_card(self, card_number: str, expiry: str, cvv: str) -> dict:
        """Validate card with Luhn algorithm and format checks."""
        card_type = self._detect_card_type(card_number)

        # Luhn check
        if not self._luhn_check(card_number):
            return {
                "valid": False,
                "card_type": card_type,
                "last_four": None,
                "error": "Card number failed validation (Luhn check)",
            }

        # Expiry check
        if not self._validate_expiry(expiry):
            return {
                "valid": False,
                "card_type": card_type,
                "last_four": None,
                "error": "Card expiry date is invalid or in the past",
            }

        # CVV check
        if not self._validate_cvv(cvv, card_type):
            expected_length = 4 if card_type == "amex" else 3
            return {
                "valid": False,
                "card_type": card_type,
                "last_four": None,
                "error": f"CVV must be {expected_length} digits",
            }

        # All checks passed
        digits = card_number.replace(" ", "")
        last_four = digits[-4:] if len(digits) >= 4 else digits

        return {
            "valid": True,
            "card_type": card_type,
            "last_four": last_four,
            "error": None,
        }

    def process_payment(
        self, card_data: dict, tier_id: str, user_id: str
    ) -> dict:
        """Process payment and return mock transaction ID."""
        card_number = card_data.get("cardNumber", "")
        expiry = card_data.get("expiryDate", "")
        cvv = card_data.get("cvv", "")

        # Validate card
        validation = self.validate_card(card_number, expiry, cvv)
        if not validation["valid"]:
            return {
                "success": False,
                "transaction_id": None,
                "card_type": None,
                "last_four": None,
                "error": validation["error"],
            }

        # Generate mock transaction ID
        import time

        transaction_id = f"mock_txn_{int(time.time() * 1000)}"

        return {
            "success": True,
            "transaction_id": transaction_id,
            "card_type": validation["card_type"],
            "last_four": validation["last_four"],
            "error": None,
        }


class StripePaymentProvider(PaymentService):
    """Stripe payment provider stub for future integration."""

    def validate_card(self, card_number: str, expiry: str, cvv: str) -> dict:
        """Stripe card validation not yet implemented."""
        raise NotImplementedError(
            "Stripe integration coming soon. Use MockPaymentProvider for now."
        )

    def process_payment(
        self, card_data: dict, tier_id: str, user_id: str
    ) -> dict:
        """Stripe payment processing not yet implemented."""
        raise NotImplementedError(
            "Stripe integration coming soon. Use MockPaymentProvider for now."
        )


def get_payment_service() -> PaymentService:
    """Get configured payment service provider.

    Returns MockPaymentProvider by default. Override by setting
    PAYMENT_PROVIDER env var to 'stripe' (when ready).
    """
    import os

    provider = os.getenv("PAYMENT_PROVIDER", "mock").lower()

    if provider == "stripe":
        return StripePaymentProvider()
    else:
        return MockPaymentProvider()
