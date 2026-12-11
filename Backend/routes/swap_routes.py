"""Swap routes for managing swap requests, approvals, and history.

Routes match the frontend API expectations:
- POST /swaps/items/{item_id}/request - Create a swap request
- POST /swaps/items/{item_id}/requests/{request_id}/approve - Approve a swap request
- POST /swaps/items/{item_id}/requests/{request_id}/reject - Reject a swap request
- POST /swaps/items/{item_id}/cancel - Cancel a swap request (requester cancels their own request)
- POST /swaps/requests/{request_id}/confirm - Buyer confirms pickup ("Got it"); pays the owner
- POST /swaps/requests/{request_id}/decline-at-pickup - Buyer turns the item down at pickup; refunds the buyer
- GET /swaps/requests - Get swap requests for authenticated user
- GET /swaps/history - Get swap history (ended swaps) for authenticated user

Pickup deadline: approving sets `pickup_by`. Both GET routes run the deadline
check first (pickup_deadline_service.run_pickup_deadlines), so swaps whose
deadline has passed are expired or marked overdue before they are listed.

Credit hold: the buyer's credits are taken when they request and held until
they confirm they have the item. Approving no longer pays the owner; the
owner is paid by the confirm endpoint.
"""

from datetime import datetime, timedelta
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, status
import re

from services import (
    activity_emails,
    auth_service,
    conversation_service,
    credit_followup_service,
    pickup_deadline_service,
    swap_service,
    storage_service,
    credit_service,
    notification_service,
    rating_service,
    swap_progress,
)
from models.rating_model import MyReviewOut
from routes.rating_routes import review_out
from services.user_service import get_user_by_id
from utils.constants import (
    TRANSACTION_TYPE_SWAP_CREDIT,
    TRANSACTION_TYPE_SWAP_DEBIT,
    TRANSACTION_TYPE_CREDIT_ADD,
)
from config_defaults.credit_config import get_tier, UNLIMITED
from models.swap_request_model import (
    DeclineAtPickupRequest,
    DeclineReason,
    SwapRequestStatus,
)

router = APIRouter(prefix="/swaps", tags=["swaps"])


def format_credits(amount) -> str:
    """Show whole credit amounts without a trailing .0 (3.0 -> "3")."""
    try:
        value = float(amount)
    except (TypeError, ValueError):
        return str(amount)
    return str(int(value)) if value.is_integer() else f"{value:g}"


def credits_phrase(amount) -> str:
    """"1 credit" or "3 credits"."""
    text = format_credits(amount)
    return f"{text} credit" if text == "1" else f"{text} credits"


def _payout_reference(request_id: str) -> str:
    """Ties the owner's payout to the swap, so it can only be made once."""
    return f"swap_payout:{request_id}"


def _hold_reference(request_id: str) -> str:
    """Ties the buyer's hold to the request, so it can only be taken once."""
    return f"swap_hold:{request_id}"


def _hold_refund_reference(request_id: str) -> str:
    """Ties giving back a pending request's hold to the request. Shared by
    reject, cancel and a failed request creation, so the hold is given back at
    most once whichever of them gets there."""
    return f"swap_hold_refund:{request_id}"


async def _make_owed_credit_change(request_id, reference_id, change, user_id) -> Optional[bool]:
    """Make a credit change already saved on the swap as credit_due.

    True: it was made. False: it certainly wasn't (the caller undoes its
    status change, clearing credit_due). None: unknown; credit_due stays and
    the scheduled job finishes it with the same reference.
    """
    try:
        await change()
        return True
    except Exception as exc:
        applied = await _credit_was_applied(user_id, reference_id)
        print(f"WARNING: credit change {reference_id} for request {request_id} reported an error: {exc}")
        return applied


async def _credit_was_applied(user_id: str, reference_id: str) -> Optional[bool]:
    """Whether a credit change tied to this reference went through: True or
    False, or None when it can't be checked. On None the caller must not undo
    its steps (the change may have been made); it records a follow-up that
    finishes the change with the same reference (see credit_followup_service)."""
    try:
        return bool(await credit_service.credit_reference_applied(user_id, reference_id))
    except Exception as exc:
        print(f"WARNING: could not check credit change {reference_id}: {exc}")
        return None


def _public_user(user: Optional[dict]) -> Optional[dict]:
    """The small, public slice of a user that swap listings show."""
    if not user:
        return None
    return {
        "id": user.get("id"),
        "username": user.get("username") or "Unknown",
        "full_name": user.get("full_name"),
    }


# How each decline reason reads in a sentence ("Reason: wrong size.").
DECLINE_REASON_TEXT = {
    DeclineReason.DAMAGED.value: "stained or damaged",
    DeclineReason.WRONG_SIZE.value: "wrong size",
    DeclineReason.NOT_AS_PICTURED.value: "not as pictured",
    DeclineReason.OTHER.value: "something else",
}


# How long a refund claim on a declined swap holds before another call may
# take it over (covers a server that stopped part way through a refund).
DECLINE_REFUND_CLAIM_SECONDS = 120


def _decline_refund_reference(request_id: str) -> str:
    """Ties the decline refund to the swap, so it can only be made once."""
    return f"decline_at_pickup_refund:{request_id}"


def _resolve_owner_id(swap_request: dict, item: Optional[dict]) -> Optional[str]:
    """The owner stored on the request, falling back to the item's owner."""
    return swap_request.get("owner_id") or (item.get("owner_id") if item else None)


async def _run_pickup_deadlines_lazily(background_tasks: Optional[BackgroundTasks]) -> None:
    """Expire or flag swaps whose pickup deadline has passed before listing
    them. A failure here must never stop someone seeing their swaps. Expiry
    emails go out after the response, so the page never waits for email."""
    try:
        await pickup_deadline_service.run_pickup_deadlines(
            defer=background_tasks.add_task if background_tasks else None
        )
    except Exception as exc:
        print(f"WARNING: pickup deadline check failed: {exc}")


async def _with_deadline(swap: dict, owner_id: Optional[str] = None) -> dict:
    """Add whether the swap's accepted pickup has passed (see the deadline
    rule), and who acts next (next_actor, next_action) for the tracker."""
    return {
        **swap,
        "overdue": pickup_deadline_service.is_overdue(swap),
        **await swap_progress.next_step_for(swap, owner_id),
    }


@router.post("/items/{item_id}/request", status_code=status.HTTP_200_OK)
async def request_swap(item_id: str, request: Request, background_tasks: BackgroundTasks):
    """Create a swap request for an item. Users cannot swap their own items.
    The owner must approve the request before credits are transferred.
    """
    # Require authentication
    user_id = auth_service.get_user_id_from_request(request)

    it = await storage_service.get_item(item_id)
    if not it:
        raise HTTPException(status_code=404, detail="item not found")

    # Check item availability early to avoid unnecessary user lookups
    if it.get("status") != "available":
        raise HTTPException(
            status_code=400,
            detail="Item is not available for swap (already pending/swapped)",
        )

    # Prevent users from swapping their own items
    item_owner_id = it.get("owner_id")
    if item_owner_id and item_owner_id == user_id:
        raise HTTPException(
            status_code=403, detail="You cannot swap or purchase your own items"
        )

    # Check if user already has a pending request for this item
    existing_requests = await swap_service.get_requests_for_requester(user_id)
    for req in existing_requests:
        if req.get("item_id") == item_id and req.get("status") == "pending":
            raise HTTPException(
                status_code=400,
                detail="You already have a pending swap request for this item",
            )

    # Get credits required from item (use new field if available, fallback to parsing description for backward compatibility)
    credits_required = it.get("credits", 1.0)  # Default is 1 credit for all items
    if credits_required is None:
        # Fallback: parse from description for backward compatibility with old items
        description = it.get("description", "")
        if description:
            credits_match = re.search(r"Credits:\s*(\d+)", description, re.IGNORECASE)
            if credits_match:
                credits_required = float(credits_match.group(1))
            else:
                credits_required = 1.0

    # Check if user has enough credits
    user = await get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="user not found")

    user_credits = user.get("credits", 0.0)
    if user_credits < credits_required:
        # Preserve legacy 402 for 1-credit defaults (test expectation),
        # but use 400 for higher-priced items to keep a clear validation error.
        status_code_val = 402 if credits_required <= 1.0 else 400
        raise HTTPException(
            status_code=status_code_val,
            detail="Insufficient credits to request this item.",
        )

    # Enforce per-tier monthly swap request cap.
    # Swapper: 10/month. Curator/Circle: unlimited.
    tier = get_tier(user.get("membership_tier"))
    monthly_cap = tier.get("monthly_swap_request_cap")
    if monthly_cap is not UNLIMITED:
        monthly_count = await swap_service.get_monthly_requests_count_for_user(
            user_id
        )
        if monthly_count >= monthly_cap:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"You've reached your monthly swap request limit "
                    f"({monthly_cap}/month on the {tier['name']} tier)."
                ),
            )

    # Atomically reserve the item to prevent race conditions. The request's id
    # is chosen now so the reservation records which request holds it.
    new_request_id = str(ObjectId())
    reserved_item = await storage_service.reserve_item_for_request(
        item_id, new_request_id
    )
    if not reserved_item:
        # Should not happen if we already checked status, but handle it
        raise HTTPException(
            status_code=400,
            detail="Item is not available for swap (already pending/swapped)",
        )
    it = reserved_item

    # Hold credits immediately so balance reflects the request. Tied to this
    # request, so the buyer is only ever charged once for it. A follow-up is
    # saved first, so a hold on a request that never gets created is always
    # given back, whatever fails below.
    hold_reference = _hold_reference(new_request_id)
    hold_refund_reference = _hold_refund_reference(new_request_id)
    hold_refund_description = (
        f"Credits refunded after failed swap request creation for item: {it.get('title')}"
    )
    try:
        await credit_followup_service.record_release_hold(
            user_id=user_id,
            amount=credits_required,
            request_id=new_request_id,
            item_id=item_id,
            hold_reference=hold_reference,
            refund_reference=hold_refund_reference,
            description=hold_refund_description,
        )
    except Exception as exc:
        it["status"] = "available"
        await storage_service.upsert_item(it)
        raise HTTPException(
            status_code=500, detail="Failed to hold credits for request"
        ) from exc
    try:
        await credit_service.deduct_credits(
            user_id=user_id,
            amount=credits_required,
            transaction_type=TRANSACTION_TYPE_SWAP_DEBIT,
            description=f"Credits held for swap request of item: {it.get('title')}",
            reference_id=hold_reference,
        )
    except ValueError as exc:
        # Release reservation and surface the error
        await credit_followup_service.clear(hold_refund_reference)
        it["status"] = "available"
        await storage_service.upsert_item(it)
        raise HTTPException(status_code=402, detail=str(exc))
    except Exception as exc:
        applied = await _credit_was_applied(user_id, hold_reference)
        if applied is not True:
            if applied is False:
                await credit_followup_service.clear(hold_refund_reference)
            # If unknown, the saved follow-up gives the hold back if it was taken.
            it["status"] = "available"
            await storage_service.upsert_item(it)
            raise HTTPException(
                status_code=500, detail="Failed to hold credits for request"
            ) from exc
        # The credits were taken even though the call reported an error (for
        # example a lost reply), so the request goes ahead.
        print(f"WARNING: hold for request {new_request_id} reported an error after it was made: {exc}")

    # Create swap request; if anything fails, refund the held credits
    try:
        swap_request = await swap_service.create_swap_request(
            item_id=item_id,
            requester_id=user_id,
            credits_required=credits_required,
            owner_id=item_owner_id,
            request_id=new_request_id,
        )
    except Exception as create_exc:
        # The request may have been saved even though the call reported an
        # error (a lost reply), so look it up before undoing anything.
        try:
            existing = await swap_service.get_swap_request(new_request_id)
        except Exception as lookup_exc:
            # Can't tell: keep the hold and the reservation. The saved
            # follow-up settles it on the next job run, giving both back only
            # if the request doesn't exist.
            print(f"WARNING: could not check whether request {new_request_id} was saved: {lookup_exc}")
            raise HTTPException(
                status_code=500,
                detail=(
                    "We couldn't confirm your request. If it wasn't saved, your "
                    "credits will be returned within a few minutes."
                ),
            ) from create_exc
        if existing:
            print(f"WARNING: request {new_request_id} was saved but reported an error: {create_exc}")
            swap_request = existing
        else:
            # Not saved: put the item back (only this request's reservation)
            # and give the hold back.
            try:
                await storage_service.release_item_reservation(item_id, new_request_id)
            except Exception as release_exc:
                print(f"WARNING: could not release item {item_id}; the job will: {release_exc}")
            try:
                await credit_service.refund_credits(
                    user_id=user_id,
                    amount=credits_required,
                    description=hold_refund_description,
                    reference_id=hold_refund_reference,
                )
            except Exception as refund_exc:
                # The saved follow-up gives the credits back on the next job run.
                raise HTTPException(
                    status_code=500,
                    detail=(
                        "Swap request failed. Your credits will be returned within a few minutes."
                    ),
                ) from refund_exc
            await credit_followup_service.clear(hold_refund_reference)
            raise create_exc

    # The request exists, so its hold stands; the follow-up isn't needed.
    await credit_followup_service.clear(hold_refund_reference)

    # Email the owner after the response, so email never slows or fails the request
    background_tasks.add_task(
        activity_emails.send_new_request_email,
        owner_id=item_owner_id,
        buyer_id=user_id,
        item_title=it.get("title") or "your item",
        credits=credits_required,
    )

    # Create notification for the item owner. The request is already made and
    # its credits held, so a failed notification must not report an error.
    try:
        requester = await get_user_by_id(user_id)
        requester_name = requester.get("username", "Someone") if requester else "Someone"
        await notification_service.create_notification(
            user_id=item_owner_id,
            event_type="new_request",
            request_id=swap_request["id"],
            item_id=item_id,
            metadata={
                "item_title": it.get("title", "Unknown Item"),
                "other_user_id": user_id,
                "other_user_name": requester_name,
                "status": "pending",
            },
        )
    except Exception as exc:
        print(f"WARNING: swap request {swap_request['id']} created but owner notification failed: {exc}")

    return {
        "status": "requested",
        "message": f"Swap request created. Waiting for owner approval.",
        "request_id": swap_request["id"],
        "item_id": item_id,
        "credits_required": credits_required,
    }


@router.post(
    "/items/{item_id}/requests/{request_id}/approve", status_code=status.HTTP_200_OK
)
async def approve_swap(
    item_id: str, request_id: str, request: Request, background_tasks: BackgroundTasks
):
    """Approve a swap request. Only the item owner can approve."""
    # Require authentication
    user_id = auth_service.get_user_id_from_request(request)

    it = await storage_service.get_item(item_id)
    if not it:
        raise HTTPException(status_code=404, detail="item not found")

    # Verify user is the owner
    item_owner_id = it.get("owner_id")
    if not item_owner_id or item_owner_id != user_id:
        raise HTTPException(
            status_code=403, detail="Only the item owner can approve swap requests"
        )

    # Get the swap request
    swap_request = await swap_service.get_swap_request(request_id)
    if not swap_request:
        raise HTTPException(status_code=404, detail="swap request not found")

    if swap_request.get("item_id") != item_id:
        raise HTTPException(status_code=400, detail="swap request does not match item")

    if swap_request.get("status") != "pending":
        raise HTTPException(
            status_code=400,
            detail=f"Swap request is not pending (current status: {swap_request.get('status')})",
        )

    requester_id = swap_request.get("requester_id")

    # Credit hold: approving means "waiting for pickup". The owner is not paid
    # here and the item stays pending; the buyer's credits stay on hold until
    # they confirm with Got it (see confirm_swap).
    # Pickup deadline: the swap must be picked up (or a pickup agreed) by
    # pickup_by, or it expires and the buyer is refunded.
    approved_now = datetime.now()
    approved = await swap_service.transition_swap_request(
        request_id,
        SwapRequestStatus.PENDING.value,
        SwapRequestStatus.APPROVED.value,
        {
            "approved_at": pickup_deadline_service.to_iso(approved_now),
            "pickup_by": pickup_deadline_service.to_iso(
                pickup_deadline_service.pickup_by_for_approval(approved_now)
            ),
        },
    )
    if not approved:
        raise HTTPException(
            status_code=400, detail="Swap request is not pending any more"
        )

    # Cancel other pending requests for this item
    await swap_service.cancel_other_pending_requests(item_id, request_id)

    # Email the buyer after the response; a failed email never changes the swap.
    background_tasks.add_task(
        activity_emails.send_request_approved_email,
        buyer_id=requester_id,
        owner_id=item_owner_id,
        item_id=item_id,
        item_title=it.get("title") or "your item",
        credits=swap_request.get("credits_required", 1.0),
    )

    # The change is saved; a failed notification must not report an error
    # (the buyer's email is already queued and still goes out).
    try:
        owner = await get_user_by_id(item_owner_id)
        owner_name = owner.get("username", "Someone") if owner else "Someone"
        await notification_service.create_notification(
            user_id=requester_id,
            event_type="approved",
            request_id=request_id,
            item_id=item_id,
            metadata={
                "item_title": it.get("title", "Unknown Item"),
                "other_user_id": item_owner_id,
                "other_user_name": owner_name,
                "status": "approved",
            },
        )
    except Exception as exc:
        print(f"WARNING: swap {request_id} approved but buyer notification failed: {exc}")

    return {
        "status": "approved",
        "message": "Swap request approved. Waiting for the buyer to confirm pickup.",
        "request_id": request_id,
        "item_id": item_id,
    }


@router.post(
    "/items/{item_id}/requests/{request_id}/reject", status_code=status.HTTP_200_OK
)
async def reject_swap(
    item_id: str, request_id: str, request: Request, background_tasks: BackgroundTasks
):
    """Reject a swap request. Only the item owner can reject."""
    # Require authentication
    user_id = auth_service.get_user_id_from_request(request)

    it = await storage_service.get_item(item_id)
    if not it:
        raise HTTPException(status_code=404, detail="item not found")

    # Verify user is the owner
    item_owner_id = it.get("owner_id")
    if not item_owner_id or item_owner_id != user_id:
        raise HTTPException(
            status_code=403, detail="Only the item owner can reject swap requests"
        )

    # Get the swap request
    swap_request = await swap_service.get_swap_request(request_id)
    if not swap_request:
        raise HTTPException(status_code=404, detail="swap request not found")

    if swap_request.get("item_id") != item_id:
        raise HTTPException(status_code=400, detail="swap request does not match item")

    if swap_request.get("status") != "pending":
        raise HTTPException(
            status_code=400,
            detail=f"Swap request is not pending (current status: {swap_request.get('status')})",
        )

    # Refund credits to requester since request was rejected
    requester_id = swap_request.get("requester_id")
    credits_required = swap_request.get("credits_required", 1.0)

    refund_reference = _hold_refund_reference(request_id)
    refund_description = f"Credits refunded for rejected swap request of item: {it.get('title')}"
    declined_email = {
        "buyer_id": requester_id,
        "owner_id": item_owner_id,
        "item_title": it.get("title") or "your item",
        "credits": credits_required,
    }

    # Guarded status change first, so a reject racing a cancel can only
    # refund once. The refund owed is saved with it, so it's finished even if
    # everything below fails.
    rejected = await swap_service.transition_swap_request(
        request_id,
        SwapRequestStatus.PENDING.value,
        SwapRequestStatus.REJECTED.value,
        {
            "credit_due": credit_followup_service.credit_due(
                requester_id,
                credits_required,
                refund_reference,
                TRANSACTION_TYPE_CREDIT_ADD,
                refund_description,
                email="send_request_declined_email",
                email_kwargs=declined_email,
            )
        },
    )
    if not rejected:
        raise HTTPException(
            status_code=400, detail="Swap request is not pending any more"
        )

    # Refund the credits that were held when request was made
    refunded = await _make_owed_credit_change(
        request_id,
        refund_reference,
        lambda: credit_service.refund_credits(
            user_id=requester_id,
            amount=credits_required,
            transaction_type=TRANSACTION_TYPE_CREDIT_ADD,
            description=refund_description,
            reference_id=refund_reference,
        ),
        requester_id,
    )
    if refunded is False:
        # Refund failed: put the request back to pending so it can be retried.
        await swap_service.update_swap_request_where(
            request_id,
            {"status": SwapRequestStatus.REJECTED.value},
            {"status": SwapRequestStatus.PENDING.value},
            ["credit_due"],
        )
        raise HTTPException(
            status_code=500, detail="Could not refund the credits. Please try again."
        )

    # Email the buyer after the response, now the decline and refund are saved.
    # If the refund isn't confirmed yet, the scheduled job sends it once it is.
    if refunded and await credit_followup_service.clear_credit_due(request_id, refund_reference):
        background_tasks.add_task(activity_emails.send_request_declined_email, **declined_email)

    # Check if there are any other pending requests for this item
    pending_requests = await swap_service.get_pending_requests_for_item(item_id)
    if not pending_requests:
        # No more pending requests, mark item as available again
        it["status"] = "available"
        await storage_service.upsert_item(it)

    # The change is saved; a failed notification must not report an error
    # (the buyer's email is already queued and still goes out).
    try:
        requester_id = swap_request.get("requester_id")
        owner = await get_user_by_id(item_owner_id)
        owner_name = owner.get("username", "Someone") if owner else "Someone"
        await notification_service.create_notification(
            user_id=requester_id,
            event_type="rejected",
            request_id=request_id,
            item_id=item_id,
            metadata={
                "item_title": it.get("title", "Unknown Item"),
                "other_user_id": item_owner_id,
                "other_user_name": owner_name,
                "status": "rejected",
            },
        )
    except Exception as exc:
        print(f"WARNING: swap {request_id} rejected but buyer notification failed: {exc}")

    return {
        "status": "rejected",
        "message": "Swap request rejected.",
        "request_id": request_id,
        "item_id": item_id,
    }


@router.post("/items/{item_id}/cancel", status_code=status.HTTP_200_OK)
async def cancel_swap(item_id: str, request: Request):
    """Cancel a pending swap request. Only the requester can cancel their own request."""
    # Require authentication
    user_id = auth_service.get_user_id_from_request(request)

    it = await storage_service.get_item(item_id)
    if not it:
        raise HTTPException(status_code=404, detail="item not found")

    # Get the pending swap request for this item made by the current user
    user_requests = await swap_service.get_requests_for_requester(user_id)
    swap_request = None

    for req in user_requests:
        if req.get("item_id") == item_id and req.get("status") == "pending":
            swap_request = req
            break

    if not swap_request:
        raise HTTPException(
            status_code=404, detail="No pending swap request found for this item"
        )

    # Verify user is the requester
    if swap_request.get("requester_id") != user_id:
        raise HTTPException(
            status_code=403,
            detail="Only the requester can cancel their own swap request",
        )

    # Refund credits to requester since they're cancelling
    credits_required = swap_request.get("credits_required", 1.0)

    cancel_id = swap_request.get("id")
    refund_reference = _hold_refund_reference(cancel_id)
    refund_description = f"Credits refunded for cancelled swap request of item: {it.get('title')}"

    # Guarded status change first, so a cancel racing a reject or approve can
    # only refund once (and never refunds an approved swap). The refund owed
    # is saved with it, so it's finished even if everything below fails.
    cancelled = await swap_service.transition_swap_request(
        cancel_id,
        SwapRequestStatus.PENDING.value,
        SwapRequestStatus.CANCELLED.value,
        {
            "credit_due": credit_followup_service.credit_due(
                user_id,
                credits_required,
                refund_reference,
                TRANSACTION_TYPE_CREDIT_ADD,
                refund_description,
            )
        },
    )
    if not cancelled:
        raise HTTPException(
            status_code=400, detail="Swap request is not pending any more"
        )

    # Refund the credits that were held when request was made
    refunded = await _make_owed_credit_change(
        cancel_id,
        refund_reference,
        lambda: credit_service.refund_credits(
            user_id=user_id,
            amount=credits_required,
            description=refund_description,
            reference_id=refund_reference,
        ),
        user_id,
    )
    if refunded is False:
        # Refund failed: put the request back to pending so it can be retried.
        await swap_service.update_swap_request_where(
            cancel_id,
            {"status": SwapRequestStatus.CANCELLED.value},
            {"status": SwapRequestStatus.PENDING.value},
            ["credit_due"],
        )
        raise HTTPException(
            status_code=500, detail="Could not refund the credits. Please try again."
        )
    if refunded:
        await credit_followup_service.clear_credit_due(cancel_id, refund_reference)

    # Check if there are any other pending requests for this item
    pending_requests = await swap_service.get_pending_requests_for_item(item_id)
    if not pending_requests:
        # No more pending requests, mark item as available again
        it["status"] = "available"
        await storage_service.upsert_item(it)

    # Create notification for the item owner
    item_owner_id = it.get("owner_id")
    requester = await get_user_by_id(user_id)
    requester_name = requester.get("username", "Someone") if requester else "Someone"

    if item_owner_id:
        await notification_service.create_notification(
            user_id=item_owner_id,
            event_type="request_cancelled",
            request_id=swap_request.get("id"),
            item_id=item_id,
            metadata={
                "item_title": it.get("title", "Unknown Item"),
                "other_user_id": user_id,
                "other_user_name": requester_name,
                "status": "cancelled",
            },
        )

    return {
        "status": "cancelled",
        "message": "Swap request cancelled successfully.",
        "request_id": swap_request.get("id"),
        "item_id": item_id,
    }


@router.post("/requests/{request_id}/confirm", status_code=status.HTTP_200_OK)
async def confirm_swap(
    request_id: str, request: Request, background_tasks: BackgroundTasks
):
    """Buyer confirms they have the item ("Got it").

    Pays the owner the held credits, marks the request completed and the item
    swapped. The status change is a guarded update (approved -> completed), and
    the owner is paid only if that update changed the request, so confirming
    twice can never pay twice.
    """
    user_id = auth_service.get_user_id_from_request(request)

    swap_request = await swap_service.get_swap_request(request_id)
    if not swap_request:
        raise HTTPException(status_code=404, detail="swap request not found")

    if swap_request.get("requester_id") != user_id:
        raise HTTPException(
            status_code=403, detail="Only the buyer can confirm this swap"
        )

    if swap_request.get("status") != SwapRequestStatus.APPROVED.value:
        raise HTTPException(
            status_code=400,
            detail=f"Swap request is not approved (current status: {swap_request.get('status')})",
        )

    item_id = swap_request.get("item_id")
    it = await storage_service.get_item(item_id) if item_id else None
    owner_id = _resolve_owner_id(swap_request, it)
    if not owner_id:
        raise HTTPException(status_code=400, detail="Could not find the item owner")

    credits_required = swap_request.get("credits_required", 1.0)
    item_title = (it or {}).get("title", "Unknown Item")
    payout_reference = _payout_reference(request_id)
    payout_description = f"Credits received from completed swap of item: {item_title}"
    released_email = {
        "owner_id": owner_id,
        "buyer_id": user_id,
        "item_title": item_title,
        "credits": credits_required,
    }

    # The payout owed is saved with the status change, so it's finished even
    # if everything below fails.
    completed = await swap_service.transition_swap_request(
        request_id,
        SwapRequestStatus.APPROVED.value,
        SwapRequestStatus.COMPLETED.value,
        {
            "completed_at": datetime.now().isoformat(),
            "credit_due": credit_followup_service.credit_due(
                owner_id,
                credits_required,
                payout_reference,
                TRANSACTION_TYPE_SWAP_CREDIT,
                payout_description,
                email="send_credits_released_email",
                email_kwargs=released_email,
            ),
        },
    )
    if not completed:
        # Another call (a second tap, or a decline) changed it first.
        raise HTTPException(status_code=400, detail="Swap request is not approved")

    async def _reopen_request():
        """Put the request back to approved so the buyer can tap Got it again."""
        await swap_service.update_swap_request_where(
            request_id,
            {"status": SwapRequestStatus.COMPLETED.value},
            {"status": SwapRequestStatus.APPROVED.value, "completed_at": None},
            ["credit_due"],
        )

    # The owner is paid last, so a failure in any earlier step can be undone
    # before any credits move, and the buyer can simply try again.
    if it:
        try:
            await storage_service.upsert_item({**it, "status": "swapped"})
        except Exception as exc:
            await _reopen_request()
            raise HTTPException(
                status_code=500, detail="Could not complete the swap. Please try again."
            ) from exc

    # Tied to this swap, so the owner is only ever paid once for it. If the
    # outcome isn't known, the swap stays completed (reopening it could let it
    # be declined after the owner was paid) and the job finishes the payout.
    paid = await _make_owed_credit_change(
        request_id,
        payout_reference,
        lambda: credit_service.add_credits(
            user_id=owner_id,
            amount=credits_required,
            transaction_type=TRANSACTION_TYPE_SWAP_CREDIT,
            description=payout_description,
            reference_id=payout_reference,
        ),
        owner_id,
    )
    if paid is False:
        # Payment failed: undo the item and the request so nothing is half done.
        if it:
            await storage_service.upsert_item({**it, "status": "pending"})
        await _reopen_request()
        raise HTTPException(
            status_code=500, detail="Could not complete the swap. Please try again."
        )

    # Email the owner after the response, now the swap is completed and paid.
    # If the payout isn't confirmed yet, the scheduled job sends it once it is.
    if paid and await credit_followup_service.clear_credit_due(request_id, payout_reference):
        background_tasks.add_task(activity_emails.send_credits_released_email, **released_email)

    # The swap is done and paid; a failed notification must not report an error.
    buyer = None
    try:
        buyer = await get_user_by_id(user_id)
        await notification_service.create_notification(
            user_id=owner_id,
            event_type="swap_completed",
            request_id=request_id,
            item_id=item_id,
            message=f"You received {format_credits(credits_required)} credits for {item_title}.",
            metadata={
                "item_title": item_title,
                "other_user_id": user_id,
                "other_user_name": (buyer or {}).get("username", "Someone"),
                "status": SwapRequestStatus.COMPLETED.value,
            },
        )
    except Exception as exc:
        print(f"WARNING: swap {request_id} completed but owner notification failed: {exc}")

    # Ask the owner to review the buyer; the buyer is asked straight after
    # Got it, in the app. A failure here must not report an error either.
    try:
        buyer_name = (buyer or {}).get("full_name") or (buyer or {}).get("username") or "the buyer"
        await notification_service.create_notification(
            user_id=owner_id,
            event_type="review_prompt",
            request_id=request_id,
            item_id=item_id,
            message=f"How was your swap with {buyer_name}?",
            metadata={
                "item_title": item_title,
                "other_user_id": user_id,
                "other_user_name": buyer_name,
            },
        )
    except Exception as exc:
        print(f"WARNING: swap {request_id} completed but review prompt failed: {exc}")

    return {
        "status": SwapRequestStatus.COMPLETED.value,
        "message": "Swap complete.",
        "request_id": request_id,
        "item_id": item_id,
    }


@router.post(
    "/requests/{request_id}/decline-at-pickup", status_code=status.HTTP_200_OK
)
async def decline_at_pickup(
    request_id: str,
    body: DeclineAtPickupRequest,
    request: Request,
    background_tasks: BackgroundTasks,
):
    """Buyer turns the item down at pickup ("Doesn't match").

    Marks the request declined_at_pickup with the reason, refunds the buyer the
    held credits, then puts the item back on the app and tells the owner.

    - The decline itself is the same guarded update as confirm
      (approved -> declined_at_pickup), so only one of Got it and Doesn't match
      can ever happen.
    - The item stays reserved until the refund has gone through, so nobody
      else can request it while the decline is being settled.
    - If a step after the decline fails, the decline stays saved and calling
      this endpoint again finishes it. The refund is tied to this swap and
      claimed on the swap first, so a retry or a second tap never refunds twice.
    """
    user_id = auth_service.get_user_id_from_request(request)

    swap_request = await swap_service.get_swap_request(request_id)
    if not swap_request:
        raise HTTPException(status_code=404, detail="swap request not found")

    if swap_request.get("requester_id") != user_id:
        raise HTTPException(
            status_code=403, detail="Only the buyer can decline this swap"
        )

    current_status = swap_request.get("status")
    # A decline that was saved but not finished (refund or relist failed)
    resuming = (
        current_status == SwapRequestStatus.DECLINED_AT_PICKUP.value
        and swap_request.get("decline_settled") is False
    )
    if current_status != SwapRequestStatus.APPROVED.value and not resuming:
        raise HTTPException(
            status_code=400,
            detail=f"Swap request is not approved (current status: {current_status})",
        )

    # Read everything needed before changing anything.
    item_id = swap_request.get("item_id")
    try:
        it = await storage_service.get_item(item_id) if item_id else None
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail="Could not decline the swap. Please try again."
        ) from exc

    if not resuming:
        declined = await swap_service.transition_swap_request(
            request_id,
            SwapRequestStatus.APPROVED.value,
            SwapRequestStatus.DECLINED_AT_PICKUP.value,
            {
                "declined_at": datetime.now().isoformat(),
                "decline_reason": body.reason.value,
                "decline_note": body.note,
                "decline_settled": False,
            },
        )
        if not declined:
            # Another call (Got it, or a second tap) changed it first.
            raise HTTPException(status_code=400, detail="Swap request is not approved")
        swap_request = declined

    declined_status = SwapRequestStatus.DECLINED_AT_PICKUP.value
    credits_required = swap_request.get("credits_required", 1.0)
    item_title = (it or {}).get("title", "Unknown Item")
    reason = swap_request.get("decline_reason")

    # 1. Refund the buyer, once for this swap. The item is still reserved.
    if not swap_request.get("refunded_at"):
        now = datetime.now()
        stale_claim = (
            now - timedelta(seconds=DECLINE_REFUND_CLAIM_SECONDS)
        ).isoformat()
        claimed = await swap_service.update_swap_request_where(
            request_id,
            {
                "status": declined_status,
                "decline_settled": False,
                "refunded_at": {"$exists": False},
                "$or": [
                    {"refund_claimed_at": {"$exists": False}},
                    {"refund_claimed_at": {"$lt": stale_claim}},
                ],
            },
            {"refund_claimed_at": now.isoformat()},
        )
        if not claimed:
            raise HTTPException(
                status_code=409,
                detail="This decline is already being processed. Please try again in a moment.",
            )

        reference_id = _decline_refund_reference(request_id)
        try:
            # Tied to this swap, so a refund that was made but reported an
            # error is never made twice; a retry only finishes what's missing.
            await credit_service.refund_credits(
                user_id=user_id,
                amount=credits_required,
                transaction_type=TRANSACTION_TYPE_CREDIT_ADD,
                description=f"Credits refunded for item declined at pickup: {item_title}",
                reference_id=reference_id,
            )
        except Exception as exc:
            await swap_service.update_swap_request_where(
                request_id, {"status": declined_status}, unset_fields=["refund_claimed_at"]
            )
            raise HTTPException(
                status_code=500,
                detail="Your decline is saved, but the refund didn't go through. Please try again.",
            ) from exc

        await swap_service.update_swap_request_where(
            request_id,
            {"status": declined_status},
            {"refunded_at": datetime.now().isoformat()},
            ["refund_claimed_at"],
        )

    # 2. Put the item back on the app, now that the buyer has their credits.
    #    Guarded on the item still being reserved for this swap, so a retry
    #    never releases another buyer's reservation.
    try:
        if item_id and it:
            await storage_service.release_item_reservation(item_id, request_id)
        settled = await swap_service.update_swap_request_where(
            request_id,
            {"status": declined_status, "decline_settled": False},
            {"decline_settled": True, "relisted_at": datetime.now().isoformat()},
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Your credits are back, but the item couldn't be put back on the app. Please try again.",
        ) from exc

    # 3. Tell the owner, once: only the call that settled the decline does.
    owner_id = _resolve_owner_id(swap_request, it)
    if settled and owner_id:
        background_tasks.add_task(
            activity_emails.send_declined_at_pickup_email,
            owner_id=owner_id,
            buyer_id=user_id,
            item_title=item_title,
            reason_text=DECLINE_REASON_TEXT.get(reason, "not given"),
            note=swap_request.get("decline_note"),
        )
        try:
            buyer = await get_user_by_id(user_id)
            buyer_name = (buyer or {}).get("username", "Someone")
            await notification_service.create_notification(
                user_id=owner_id,
                event_type=declined_status,
                request_id=request_id,
                item_id=item_id,
                message=(
                    f"{buyer_name} declined {item_title} at pickup. "
                    f"Reason: {DECLINE_REASON_TEXT.get(reason, 'not given')}."
                ),
                metadata={
                    "item_title": item_title,
                    "other_user_id": user_id,
                    "other_user_name": buyer_name,
                    "status": declined_status,
                    "decline_reason": reason,
                    "decline_note": swap_request.get("decline_note"),
                },
            )
        except Exception as exc:
            print(f"WARNING: swap {request_id} declined but owner notification failed: {exc}")

    return {
        "status": declined_status,
        "message": f"Your {credits_phrase(credits_required)} {'is' if float(credits_required) == 1 else 'are'} back.",
        "request_id": request_id,
        "item_id": item_id,
        "credits_refunded": credits_required,
    }


@router.get("/requests", status_code=status.HTTP_200_OK)
async def get_swap_requests(request: Request, background_tasks: BackgroundTasks = None):
    """Get swap requests for the authenticated user.
    Returns pending requests for items owned by the user (as owner)
    and all requests made by the user (as requester).
    """
    # Require authentication
    user_id = auth_service.get_user_id_from_request(request)

    await _run_pickup_deadlines_lazily(background_tasks)

    # Requests on my items that are still in progress (pending or approved)
    owner_requests = await swap_service.get_requests_for_owner(user_id)

    # Get requests as requester (requests I made)
    requester_requests = await swap_service.get_requests_for_requester(user_id)

    # Enrich requests with item and user information
    enriched_owner_requests = []
    for req in owner_requests:
        item = await storage_service.get_item(req.get("item_id"))
        requester = await get_user_by_id(req.get("requester_id"))
        enriched_owner_requests.append(
            {**await _with_deadline(req, user_id), "item": item, "requester": _public_user(requester)}
        )

    enriched_requester_requests = []
    for req in requester_requests:
        item = await storage_service.get_item(req.get("item_id"))
        owner_id = _resolve_owner_id(req, item)
        owner = await get_user_by_id(owner_id) if owner_id else None
        enriched_requester_requests.append(
            {**await _with_deadline(req, owner_id), "item": item, "owner": _public_user(owner)}
        )

    return {
        "as_owner": enriched_owner_requests,  # Pending and approved requests on my items
        "as_requester": enriched_requester_requests,  # Requests I made
    }


@router.get("/history", status_code=status.HTTP_200_OK)
async def get_swap_history(request: Request, background_tasks: BackgroundTasks = None):
    """Get swap history for the authenticated user: swaps that have ended."""
    user_id = auth_service.get_user_id_from_request(request)

    await _run_pickup_deadlines_lazily(background_tasks)

    ended_swaps = await swap_service.get_ended_swaps_for_user(user_id)

    enriched_swaps = []
    for swap in ended_swaps:
        item = await storage_service.get_item(swap.get("item_id"))
        requester = await get_user_by_id(swap.get("requester_id"))
        item_owner_id = _resolve_owner_id(swap, item)
        owner_user = await get_user_by_id(item_owner_id) if item_owner_id else None

        enriched_swaps.append(
            {
                **await _with_deadline(swap, item_owner_id),
                # Keep owner_id visible even if the item has since been deleted
                "owner_id": item_owner_id,
                "item": item,
                "requester": _public_user(requester),
                "owner": (
                    {
                        "id": item_owner_id,
                        "username": (
                            owner_user.get("username") if owner_user else "Unknown"
                        ),
                        "full_name": (
                            owner_user.get("full_name") if owner_user else None
                        ),
                    }
                    if item_owner_id
                    else None
                ),
            }
        )

    # Whether I've reviewed each completed swap, so History can offer
    # "Leave a review" until I have (one query for the whole list).
    completed_ids = [s.get("id") for s in enriched_swaps if s.get("status") == "completed"]
    try:
        reviewed = await rating_service.reviewed_swap_ids(user_id, completed_ids)
    except Exception as exc:
        print(f"WARNING: could not load which swaps {user_id} has reviewed: {exc}")
        reviewed = None
    for swap in enriched_swaps:
        if swap.get("status") == "completed":
            swap["reviewed_by_me"] = None if reviewed is None else swap.get("id") in reviewed

    return enriched_swaps


@router.post("/requests/{request_id}/conversation", status_code=status.HTTP_200_OK)
async def open_swap_conversation(request_id: str, request: Request):
    """The conversation between the two people in a swap, about its item,
    opened if there isn't one yet. Either person can open it, so the tracker
    can take the owner to suggest or answer a pickup too."""
    user_id = auth_service.get_user_id_from_request(request)
    swap_request = await swap_service.get_swap_request(request_id)
    if not swap_request:
        raise HTTPException(status_code=404, detail="Swap request not found")
    item_id = swap_request.get("item_id")
    item = await storage_service.get_item(item_id) if item_id else None
    buyer_id = swap_request.get("requester_id")
    owner_id = _resolve_owner_id(swap_request, item)
    if user_id not in (buyer_id, owner_id):
        raise HTTPException(status_code=403, detail="Only the two people in a swap can open its conversation")
    if not item or not owner_id or not buyer_id or owner_id == buyer_id:
        raise HTTPException(status_code=400, detail="This swap has no conversation to open")
    conversation = await conversation_service.open_conversation(
        item_id=item.get("id") or item_id, owner_id=owner_id, buyer_id=buyer_id
    )
    return {"id": conversation.get("id")}


@router.get("/requests/{request_id}/my-review", response_model=MyReviewOut)
async def get_my_review(request_id: str, request: Request):
    """Whether I've reviewed this swap, and my review if I have. Only for the
    two people in the swap."""
    user_id = auth_service.get_user_id_from_request(request)
    swap_request = await swap_service.get_swap_request(request_id)
    if not swap_request:
        raise HTTPException(status_code=404, detail="Swap request not found")
    item = (
        await storage_service.get_item(swap_request.get("item_id"))
        if swap_request.get("item_id")
        else None
    )
    if user_id not in (swap_request.get("requester_id"), _resolve_owner_id(swap_request, item)):
        raise HTTPException(status_code=403, detail="Only the two people in a swap can see this")

    review = await rating_service.get_my_review(swap_request.get("id") or request_id, user_id)
    return MyReviewOut(reviewed=review is not None, review=review_out(review) if review else None)
