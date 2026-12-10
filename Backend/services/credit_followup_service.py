"""Finishing credit changes whose outcome wasn't known.

A credit change tied to a reference (a refund, a payout, a hold, a top-up)
can report an error after it went through, and the check of whether it went
through can fail too. The route then can't tell, so instead of undoing its
own steps (which could leave money moved for a swap that's open again) it
keeps the swap where it is and records a follow-up here. The scheduled job
finishes each follow-up with the same reference, so the change ends up made
exactly once.

Two kinds:
- "add": make sure the credits were added (a refund, payout or top-up).
  Adding with the reference is safe to repeat.
- "release_hold": a request whose hold may have been taken but which was
  never created. If the hold went through, give it back under the request's
  refund reference; if it didn't, there's nothing to do.
"""

from datetime import datetime
from typing import Optional

from database.connection import get_db
from services import credit_service

COLLECTION = "credit_followups"


async def record_add(
    user_id: str, amount: float, reference_id: str, transaction_type: str, description: str
) -> None:
    await _record(
        {
            "kind": "add",
            "user_id": user_id,
            "amount": amount,
            "reference_id": reference_id,
            "transaction_type": transaction_type,
            "description": description,
        }
    )


async def record_release_hold(
    user_id: str, amount: float, hold_reference: str, refund_reference: str, description: str
) -> None:
    await _record(
        {
            "kind": "release_hold",
            "user_id": user_id,
            "amount": amount,
            "hold_reference": hold_reference,
            "reference_id": refund_reference,
            "description": description,
        }
    )


async def _record(followup: dict) -> None:
    """Keyed by the reference, so recording the same follow-up twice keeps one."""
    try:
        await get_db()[COLLECTION].find_one_and_update(
            {"reference_id": followup["reference_id"]},
            {"$setOnInsert": {**followup, "created_at": datetime.now().isoformat()}},
            upsert=True,
        )
    except Exception as exc:
        # Nothing more can be done here; the log is the record.
        print(f"ERROR: could not record credit follow-up {followup}: {exc}")


async def _finish(followup: dict) -> None:
    if followup["kind"] == "add":
        await credit_service.add_credits(
            user_id=followup["user_id"],
            amount=followup["amount"],
            transaction_type=followup["transaction_type"],
            description=followup["description"],
            reference_id=followup["reference_id"],
        )
    elif followup["kind"] == "release_hold":
        if await credit_service.credit_reference_applied(
            followup["user_id"], followup["hold_reference"]
        ):
            await credit_service.refund_credits(
                user_id=followup["user_id"],
                amount=followup["amount"],
                description=followup["description"],
                reference_id=followup["reference_id"],
            )


async def run_credit_followups(now: Optional[datetime] = None) -> int:
    """Finish every recorded follow-up. One that fails stays for the next
    run. Returns how many were finished."""
    collection = get_db()[COLLECTION]
    finished = 0
    for followup in await collection.find({}).to_list(length=None):
        try:
            await _finish(followup)
        except Exception as exc:
            print(f"WARNING: credit follow-up {followup.get('reference_id')} not finished yet: {exc}")
            continue
        await collection.delete_one({"_id": followup["_id"]})
        finished += 1
    return finished
