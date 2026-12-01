"""Credit-related routes"""

from fastapi import APIRouter, HTTPException, Depends, Header
from typing import Optional
from pydantic import BaseModel
from services import credit_service, auth_service
from models.transaction_model import TransactionCreate, TransactionOut
from config_defaults.credit_config import CREDIT_PACKS, get_pack
from utils.constants import TRANSACTION_TYPE_TOPUP

router = APIRouter(prefix="/credits", tags=["credits"])


class TopupRequest(BaseModel):
    pack_id: str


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


@router.post("/add")
async def add_credits(amount: float, user_id: str = Depends(get_current_user_id)):
    """Add credits to user's account"""
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be positive")

    try:
        new_balance = await credit_service.add_credits(user_id, amount)
        return {
            "user_id": user_id,
            "amount_added": amount,
            "new_balance": new_balance,
            "message": f"Successfully added {amount} credits",
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error adding credits: {str(e)}")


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


@router.post("/topup")
async def topup_credits(
    payload: TopupRequest,
    user_id: str = Depends(get_current_user_id),
):
    """Purchase a credit top-up pack.

    This is the in-app purchase entry point. Payment processing is
    intentionally not implemented here — once payment succeeds via the
    payment provider, the client (or a webhook) calls this endpoint to
    credit the user's account.
    """
    pack = get_pack(payload.pack_id)
    if not pack:
        raise HTTPException(
            status_code=404, detail=f"Unknown pack: {payload.pack_id}"
        )

    try:
        new_balance = await credit_service.add_credits(
            user_id=user_id,
            amount=float(pack["credits"]),
            transaction_type=TRANSACTION_TYPE_TOPUP,
            description=(
                f"Top-up: {pack['credits']} credits "
                f"for ${pack['price_usd']:.2f}"
            ),
        )
        return {
            "user_id": user_id,
            "pack": pack,
            "credits_added": pack["credits"],
            "new_balance": new_balance,
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error processing top-up: {str(e)}"
        )
