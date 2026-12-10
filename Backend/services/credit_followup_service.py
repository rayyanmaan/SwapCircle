"""Making sure a credit change that a route started is finished exactly once.

Every change here is tied to a reference, so making it again is safe: a
second attempt changes nothing. What matters is that the intent to make it
is saved before the change is tried, so it can be finished even if the
change, the check of whether it went through, and everything after fail.

On a swap (reject, cancel, Got it), the owed change is saved on the swap as
`credit_due`, in the same guarded write that changes its status, so there's
no separate write that could fail. The route clears it once the change is
made. Anything still due a few minutes later is finished by the scheduled
job, which also sends the email the route held back.

Without a swap to save it on (the hold taken when a request is made, a paid
top-up), a follow-up is saved in `credit_followups` before the change is
tried and removed once it's done:
- "add": add the credits (a paid top-up). Safe to repeat.
- "release_hold": the hold on a request that might not have been created.
  Once the request exists, the hold and the item's reservation are
  legitimate and nothing is done. If it was never created, the hold is given
  back (if it was taken) under the request's refund reference, and the item
  is released if it's still reserved for that request.
"""

from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Optional

from database.connection import get_db
from services import activity_emails, credit_service

COLLECTION = "credit_followups"

# How long a route has to finish its own change before the job takes over.
GRACE = timedelta(minutes=2)


def _now_iso(now: Optional[datetime] = None) -> str:
    return (now or datetime.now()).isoformat()


# ---- changes owed on a swap -----------------------------------------------------


def credit_due(
    user_id: str,
    amount: float,
    reference_id: str,
    transaction_type: str,
    description: str,
    email: Optional[str] = None,
    email_kwargs: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """The `credit_due` saved on a swap with its status change. `email` names
    the activity_emails sender to call once the change is made."""
    due: Dict[str, Any] = {
        "user_id": user_id,
        "amount": amount,
        "reference_id": reference_id,
        "transaction_type": transaction_type,
        "description": description,
        "since": _now_iso(),
    }
    if email:
        due["email"] = {"name": email, "kwargs": email_kwargs or {}}
    return due


async def clear_credit_due(request_id: str, reference_id: str) -> bool:
    """Clear the swap's credit_due after the change was made. True if this
    call cleared it (so this caller sends the email); False if it was already
    cleared or couldn't be, in which case the job finishes it."""
    from services import swap_service

    try:
        cleared = await swap_service.update_swap_request_where(
            request_id, {"credit_due.reference_id": reference_id}, unset_fields=["credit_due"]
        )
    except Exception as exc:
        print(f"WARNING: could not clear credit due {reference_id}; the job will: {exc}")
        return False
    return cleared is not None


async def _finish_swap_due(swap: Dict[str, Any]) -> None:
    from services import swap_service

    due = swap["credit_due"]
    request_id = swap.get("id") or str(swap["_id"])
    await credit_service.add_credits(
        user_id=due["user_id"],
        amount=due["amount"],
        transaction_type=due["transaction_type"],
        description=due["description"],
        reference_id=due["reference_id"],
    )
    cleared = await swap_service.update_swap_request_where(
        request_id, {"credit_due.reference_id": due["reference_id"]}, unset_fields=["credit_due"]
    )
    email = due.get("email")
    if cleared is not None and email:
        try:
            await getattr(activity_emails, email["name"])(**email["kwargs"])
        except Exception as exc:
            print(f"WARNING: email after credit due {due['reference_id']} failed: {exc}")


# ---- changes with no swap to save them on ------------------------------------------


async def record_add(
    user_id: str, amount: float, reference_id: str, transaction_type: str, description: str
) -> None:
    """Save the intent before adding. Raises if it couldn't be saved."""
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
    user_id: str,
    amount: float,
    request_id: str,
    hold_reference: str,
    refund_reference: str,
    description: str,
    item_id: Optional[str] = None,
) -> None:
    """Save the intent before taking a request's hold. Raises if it couldn't
    be saved, in which case the hold must not be taken."""
    await _record(
        {
            "kind": "release_hold",
            "user_id": user_id,
            "amount": amount,
            "request_id": request_id,
            "item_id": item_id,
            "hold_reference": hold_reference,
            "reference_id": refund_reference,
            "description": description,
        }
    )


async def _record(followup: Dict[str, Any]) -> None:
    """Keyed by the reference, so saving the same follow-up twice keeps one."""
    try:
        db = get_db()
    except RuntimeError:
        # No database connected at all (test environments), as in credit_service.
        return
    await db[COLLECTION].find_one_and_update(
        {"reference_id": followup["reference_id"]},
        {"$setOnInsert": {**followup, "created_at": _now_iso()}},
        upsert=True,
    )


async def clear(reference_id: str) -> None:
    """Remove a follow-up once its change is done. A failure is harmless: the
    job finds the change already made and removes it then."""
    try:
        await get_db()[COLLECTION].delete_one({"reference_id": reference_id})
    except Exception as exc:
        print(f"WARNING: could not clear credit follow-up {reference_id}: {exc}")


async def _finish_followup(followup: Dict[str, Any]) -> None:
    if followup["kind"] == "add":
        await credit_service.add_credits(
            user_id=followup["user_id"],
            amount=followup["amount"],
            transaction_type=followup["transaction_type"],
            description=followup["description"],
            reference_id=followup["reference_id"],
        )
    elif followup["kind"] == "release_hold":
        from services import swap_service

        from services import storage_service

        if await swap_service.get_swap_request(followup["request_id"]):
            return  # the request was made, so its hold and reservation stand
        if await credit_service.credit_reference_applied(
            followup["user_id"], followup["hold_reference"]
        ):
            await credit_service.refund_credits(
                user_id=followup["user_id"],
                amount=followup["amount"],
                description=followup["description"],
                reference_id=followup["reference_id"],
            )
        if followup.get("item_id"):
            # Only this request's reservation; a newer buyer's is left alone.
            await storage_service.release_item_reservation(
                followup["item_id"], followup["request_id"]
            )


# ---- the scheduled job ---------------------------------------------------------------


async def _each(items, finish: Callable, label: Callable) -> int:
    finished = 0
    for item in items:
        try:
            await finish(item)
        except Exception as exc:
            print(f"WARNING: credit follow-up {label(item)} not finished yet: {exc}")
            continue
        finished += 1
    return finished


async def run_credit_followups(now: Optional[datetime] = None) -> int:
    """Finish every change still owed after the grace period. One that fails
    stays for the next run. Returns how many were finished."""
    cutoff = _now_iso((now or datetime.now()) - GRACE)
    db = get_db()

    swaps = await db["swap_requests"].find(
        {"credit_due": {"$exists": True}, "credit_due.since": {"$lt": cutoff}}
    ).to_list(length=None)
    finished = await _each(swaps, _finish_swap_due, lambda s: s["credit_due"]["reference_id"])

    followups = await db[COLLECTION].find({"created_at": {"$lt": cutoff}}).to_list(length=None)

    async def finish_and_remove(followup):
        await _finish_followup(followup)
        await db[COLLECTION].delete_one({"_id": followup["_id"]})

    finished += await _each(followups, finish_and_remove, lambda f: f["reference_id"])
    return finished
