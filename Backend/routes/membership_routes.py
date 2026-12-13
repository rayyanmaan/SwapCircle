"""Membership tier routes.

Exposes the tier catalog, the current user's tier info, and tier
upgrade/cancel endpoints. Payment integration is intentionally not
implemented here — these endpoints flip the tier flag once the client
or a payment webhook confirms a successful purchase.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from config_defaults.credit_config import (
    MEMBERSHIP_TIERS,
    PAID_TIERS,
    TIER_SWAPPER,
    get_tier,
)
from services import credit_service
from services.user_service import get_user_by_id, update_user
from services.payment_service import get_payment_service
from utils.constants import TRANSACTION_TYPE_MEMBERSHIP_BONUS
from routes.credit_routes import get_current_user_id
from models.payment_model import CardData

router = APIRouter(prefix="/membership", tags=["membership"])


class UpgradeRequest(BaseModel):
    tierId: str
    cardData: CardData


def _month_key(dt: datetime) -> str:
    return f"{dt.year:04d}-{dt.month:02d}"


async def _grant_monthly_bonus_if_due(user: dict) -> dict:
    """Grant this month's bonus credits if the user is on a paid tier
    and hasn't received them yet this calendar month.

    Returns the (possibly updated) user document.
    """
    tier = get_tier(user.get("membership_tier"))
    bonus = float(tier.get("monthly_bonus_credits") or 0.0)
    if bonus <= 0:
        return user

    now = datetime.now()
    current_month = _month_key(now)
    last = user.get("membership_bonus_last_granted")
    if last == current_month:
        return user

    # Tied to the month, so two requests at once (or a retry) can't pay it twice.
    await credit_service.add_credits(
        user_id=user["id"],
        amount=bonus,
        transaction_type=TRANSACTION_TYPE_MEMBERSHIP_BONUS,
        description=(
            f"Monthly bonus credits ({tier['name']} tier, {current_month})"
        ),
        reference_id=f"membership_bonus:{current_month}",
    )
    await update_user(
        user["id"], {"membership_bonus_last_granted": current_month}
    )
    refreshed = await get_user_by_id(user["id"])
    return refreshed or user


@router.get("/tiers")
async def list_tiers():
    """Public catalog of all membership tiers."""
    return {"tiers": list(MEMBERSHIP_TIERS.values())}


@router.get("/me")
async def get_my_membership(user_id: str = Depends(get_current_user_id)):
    """Get the current user's tier and applicable perks."""
    user = await get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="user not found")
    # Drip bonus credits if this is the first call this month
    user = await _grant_monthly_bonus_if_due(user)
    tier = get_tier(user.get("membership_tier"))
    return {
        "user_id": user_id,
        "tier": tier,
        "credits": user.get("credits", 0.0),
        "membership_bonus_last_granted": user.get(
            "membership_bonus_last_granted"
        ),
    }


@router.post("/upgrade")
async def upgrade_membership(
    payload: UpgradeRequest,
    user_id: str = Depends(get_current_user_id),
):
    """Upgrade the current user to a paid tier.

    Validates payment card server-side and only upgrades if payment
    validation succeeds. The user is immediately granted the new
    tier's monthly bonus on successful upgrade.
    """
    if payload.tierId not in PAID_TIERS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"tier must be one of: {', '.join(sorted(PAID_TIERS))}"
            ),
        )

    # Validate cardholder name
    if not payload.cardData.cardholderName or not payload.cardData.cardholderName.strip():
        raise HTTPException(
            status_code=400,
            detail="Cardholder name is required",
        )

    # Get payment service and validate card
    payment_service = get_payment_service()
    payment_result = payment_service.process_payment(
        {
            "cardNumber": payload.cardData.cardNumber,
            "expiryDate": payload.cardData.expiryDate,
            "cvv": payload.cardData.cvv,
            "cardholderName": payload.cardData.cardholderName,
        },
        tier_id=payload.tierId,
        user_id=user_id,
    )

    # Return payment validation error if present
    if not payment_result["success"]:
        raise HTTPException(
            status_code=400,
            detail=payment_result["error"],
        )

    # Payment validated; update user tier
    user = await get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="user not found")

    await update_user(
        user_id,
        {
            "membership_tier": payload.tierId,
            # Reset so the new tier's bonus is granted on next /me call
            "membership_bonus_last_granted": None,
        },
    )
    refreshed = await get_user_by_id(user_id)
    refreshed = await _grant_monthly_bonus_if_due(refreshed)
    return {
        "user_id": user_id,
        "tier": get_tier(refreshed.get("membership_tier")),
        "credits": refreshed.get("credits", 0.0),
        "transaction_id": payment_result.get("transaction_id"),
    }


@router.post("/cancel")
async def cancel_membership(user_id: str = Depends(get_current_user_id)):
    """Drop the current user back to the free (Swapper) tier."""
    user = await get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="user not found")

    await update_user(
        user_id,
        {
            "membership_tier": TIER_SWAPPER,
            "membership_bonus_last_granted": None,
        },
    )
    return {"user_id": user_id, "tier": get_tier(TIER_SWAPPER)}
