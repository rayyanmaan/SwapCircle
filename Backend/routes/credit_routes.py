"""Credit-related routes"""

from fastapi import APIRouter, HTTPException, Depends, Header
from typing import Optional
from pydantic import BaseModel
from services import credit_service, credit_followup_service, auth_service
from models.transaction_model import TransactionCreate, TransactionOut
from config_defaults.credit_config import CREDIT_PACKS, get_pack
from utils.constants import TRANSACTION_TYPE_TOPUP
from models.payment_model import CardData
from services.payment_service import get_payment_service

router = APIRouter(prefix="/credits", tags=["credits"])


class TopupRequest(BaseModel):
    pack_id: str
    cardData: CardData


def get_current_user_id(authorization: Optional[str] = Header(None)) -> str:
    """Extract and validate user ID from authorization header"""
    if not authorization:
        raise HTTPException(status_code=401, detail="Authorization header required")

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(status_code=401, detail="Invalid authorization header")

    token = parts[1]
    if not auth_service.verify_access_token(token):
        raise HTTPException(status_code=401, detail="Invalid token")

    user_id = auth_service.get_user_id_from_token(token, expected_type="access")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid token format")
    return user_id


@router.get("/balance")
async def get_balance(user_id: str = Depends(get_current_user_id)):
    """Get current user's credit balance"""
    try:
        balance = await credit_service.get_user_balance(user_id)
        return {"user_id": user_id, "balance": balance}
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error retrieving balance: {str(e)}"
        )


# There is intentionally no public "add credits" endpoint. Credits are only
# granted by listing items, approved swaps, refunds, membership bonuses and
# paid top-ups (see /topup), all of which go through credit_service.


@router.post("/deduct")
async def deduct_credits(amount: float, user_id: str = Depends(get_current_user_id)):
    """Deduct credits from user's account (for swaps/purchases)"""
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be positive")

    try:
        new_balance = await credit_service.deduct_credits(user_id, amount)
        return {
            "user_id": user_id,
            "amount_deducted": amount,
            "new_balance": new_balance,
            "message": f"Successfully deducted {amount} credits",
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error deducting credits: {str(e)}"
        )


@router.get("/transactions")
async def get_user_transactions(user_id: str = Depends(get_current_user_id)):
    """Get transaction history for current user"""
    try:
        transactions = await credit_service.get_user_transactions(user_id)
        return {"user_id": user_id, "transactions": transactions}
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error retrieving transactions: {str(e)}"
        )


@router.get("/packs")
async def list_credit_packs():
    """List available credit top-up packs.

    Packs are available to every tier (one-time purchases).
    """
    return {"packs": list(CREDIT_PACKS.values())}


async def _credit_was_applied(user_id: str, reference_id: str) -> Optional[bool]:
    """True or False, or None when it can't be checked."""
    try:
        return bool(await credit_service.credit_reference_applied(user_id, reference_id))
    except Exception as exc:
        print(f"WARNING: could not check credit change {reference_id}: {exc}")
        return None


@router.post("/topup")
async def topup_credits(
    payload: TopupRequest,
    user_id: str = Depends(get_current_user_id),
):
    """Purchase a credit top-up pack.

    The card is validated and charged through the configured payment
    provider (a mock provider by default) before any credits are added.
    """
    pack = get_pack(payload.pack_id)
    if not pack:
        raise HTTPException(
            status_code=404, detail=f"Unknown pack: {payload.pack_id}"
        )

    if not payload.cardData.cardholderName.strip():
        raise HTTPException(status_code=400, detail="Cardholder name is required")

    payment_result = get_payment_service().process_payment(
        payload.cardData.model_dump()
        if hasattr(payload.cardData, "model_dump")
        else payload.cardData.dict(),
        tier_id=f"pack:{pack['id']}",
        user_id=user_id,
    )
    if not payment_result["success"]:
        raise HTTPException(status_code=400, detail=payment_result["error"])

    # Tied to this payment, so a paid top-up adds its credits exactly once.
    payment_id = payment_result.get("transaction_id")
    reference_id = f"topup:{payment_id}" if payment_id else None
    try:
        try:
            new_balance = await credit_service.add_credits(
                user_id=user_id,
                amount=float(pack["credits"]),
                transaction_type=TRANSACTION_TYPE_TOPUP,
                description=(
                    f"Top-up: {pack['credits']} credits "
                    f"for ${pack['price_usd']:.2f}"
                ),
                reference_id=reference_id,
            )
        except Exception as exc:
            # The credits may have been added even though the call reported an
            # error (for example a lost reply): the card was charged, so report
            # success rather than invite a second payment.
            if not reference_id:
                raise
            applied = await _credit_was_applied(user_id, reference_id)
            if applied is None:
                # The card was charged; the scheduled job makes sure the
                # credits are added, once, with the same reference.
                await credit_followup_service.record_add(
                    user_id=user_id,
                    amount=float(pack["credits"]),
                    reference_id=reference_id,
                    transaction_type=TRANSACTION_TYPE_TOPUP,
                    description=(
                        f"Top-up: {pack['credits']} credits "
                        f"for ${pack['price_usd']:.2f}"
                    ),
                )
                raise HTTPException(
                    status_code=500,
                    detail="Your payment went through. Your credits will be added in a few minutes.",
                ) from exc
            if not applied:
                raise
            print(f"WARNING: top-up {reference_id} reported an error after it was made: {exc}")
            new_balance = await credit_service.get_user_balance(user_id)
        return {
            "user_id": user_id,
            "pack": pack,
            "credits_added": pack["credits"],
            "new_balance": new_balance,
            "transaction_id": payment_result.get("transaction_id"),
        }
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error processing top-up: {str(e)}"
        )
