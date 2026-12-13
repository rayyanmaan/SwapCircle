"""Pickup deadline: approved swaps don't stay open for ever.

The pickup deadline rule:
- While no pickup is agreed, `pickup_by` is 3 days after approval.
- When a pickup is accepted, `pickup_by` becomes 1 day after the accepted
  pickup time.
- A suggested pickup time must be in the future and no later than 7 days
  after approval.
- A swap expires only when it is `approved`, has no accepted pickup, and
  `pickup_by` has passed. Expiry refunds the buyer and makes the item
  available again.
- When a pickup was accepted and `pickup_by` passes without Got it or
  Doesn't match, the swap stays `approved` and the credits stay held. The
  buyer gets one in-app reminder, and both people see "Pickup time passed".
  Nothing is paid or refunded.

`run_pickup_deadlines(now)` does all of the deadline work. It runs lazily
whenever someone loads their swap requests or history, and from the
scheduled job. Nothing here ever pays the owner.
"""

from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from database import connection
from models.swap_request_model import SwapRequestStatus
from services import (
    activity_emails,
    credit_service,
    notification_service,
    storage_service,
    swap_service,
)
from utils.constants import TRANSACTION_TYPE_CREDIT_ADD

# The deadline rule's windows.
PICKUP_WINDOW = timedelta(days=3)
ACCEPTED_PICKUP_GRACE = timedelta(days=1)
LATEST_PICKUP_AFTER_APPROVAL = timedelta(days=7)

# The deadline email goes out once pickup_by is less than this far away.
DEADLINE_EMAIL_WINDOW = timedelta(hours=24)

# How long a claim on one person's deadline email holds before another run
# may take it over (covers a run that stopped between claiming and sending).
# Shorter than the job's 15 minutes, so the next run retries it.
DEADLINE_EMAIL_CLAIM_TTL = timedelta(minutes=10)

# How long a refund claim on an expired swap holds before another run may
# take it over (covers a run that stopped part way through a refund).
EXPIRY_REFUND_CLAIM_SECONDS = 120

APPROVED = SwapRequestStatus.APPROVED.value
EXPIRED = SwapRequestStatus.EXPIRED.value

EXPIRED_TEXT_BUYER = (
    "This swap expired because no pickup was agreed. Your {credits} {verb} back."
)
OVERDUE_TEXT = "Did you get {item}? Tap Got it or Doesn't match to finish the swap."

# Notifications name the item, since someone may have several swaps going.
EXPIRED_NOTIFICATION_PREFIX = 'Your swap for "{item}" expired because no pickup was agreed.'


def to_iso(moment: datetime) -> str:
    """Swap times are stored as server-local ISO strings with microseconds, so
    they compare correctly as strings."""
    return moment.isoformat(timespec="microseconds")


def parse_time(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def pickup_by_for_approval(approved_at: datetime) -> datetime:
    """No pickup agreed yet: 3 days after approval."""
    return approved_at + PICKUP_WINDOW


def pickup_by_for_accepted_pickup(pickup_time: datetime) -> datetime:
    """A pickup was accepted: 1 day after the pickup time."""
    return pickup_time + ACCEPTED_PICKUP_GRACE


def has_accepted_pickup(swap: Dict[str, Any]) -> bool:
    return bool(swap.get("pickup_time"))


def is_overdue(swap: Dict[str, Any], now: Optional[datetime] = None) -> bool:
    """Approved, with an accepted pickup, and pickup_by has passed."""
    if swap.get("status") != APPROVED or not has_accepted_pickup(swap):
        return False
    pickup_by = parse_time(swap.get("pickup_by"))
    return bool(pickup_by and pickup_by < (now or datetime.now()))


def _expiry_refund_reference(request_id: str) -> str:
    """Ties the expiry refund to the swap, so it can only be made once."""
    return f"pickup_expired_refund:{request_id}"


def _credits_phrase(amount) -> tuple:
    value = float(amount or 0)
    text = str(int(value)) if value.is_integer() else f"{value:g}"
    return (f"{text} credit", "is") if text == "1" else (f"{text} credits", "are")


def expired_text_for_buyer(credits_required) -> str:
    credits, verb = _credits_phrase(credits_required)
    return EXPIRED_TEXT_BUYER.format(credits=credits, verb=verb)


def expired_notification(item_title: str, credits_required=None, is_owner=False) -> str:
    prefix = EXPIRED_NOTIFICATION_PREFIX.format(item=item_title)
    if is_owner:
        return f"{prefix} Your item is listed again."
    credits, verb = _credits_phrase(credits_required)
    return f"{prefix} Your {credits} {verb} back."


async def _find(query: Dict[str, Any]) -> List[Dict[str, Any]]:
    cursor = connection.get_db()["swap_requests"].find(query)
    docs = await cursor.to_list(length=None)
    return [swap_service._convert_id(doc) for doc in docs]


async def _backfill_missing_deadlines(now: datetime) -> None:
    """Swaps approved before deadlines existed have no pickup_by. They get a
    fresh 3 days from the first time they are seen, rather than expiring at
    once for a deadline nobody was shown."""
    for swap in await _find({"status": APPROVED, "pickup_by": None}):
        await swap_service.update_swap_request_where(
            swap["id"],
            {"status": APPROVED, "pickup_by": None},
            {"pickup_by": to_iso(pickup_by_for_approval(now))},
        )


async def _settle_expiry(
    swap: Dict[str, Any], now: datetime, defer: Optional[Callable] = None
) -> bool:
    """Refund the buyer once, put the item back, and tell both people.

    Safe to call again on a swap that is expired but not settled: each step is
    guarded, and the refund is claimed on the swap and tied to it.
    Returns True if this call settled the expiry.
    """
    request_id = swap["id"]
    buyer_id = swap.get("requester_id")
    credits_required = swap.get("credits_required", 1.0)
    item_id = swap.get("item_id")
    item = await storage_service.get_item(item_id) if item_id else None
    item_title = (item or {}).get("title", "an item")

    # 1. Refund the buyer, once for this swap. The item is still reserved.
    if not swap.get("refunded_at"):
        stale_claim = to_iso(now - timedelta(seconds=EXPIRY_REFUND_CLAIM_SECONDS))
        claimed = await swap_service.update_swap_request_where(
            request_id,
            {
                "status": EXPIRED,
                "expiry_settled": False,
                "refunded_at": {"$exists": False},
                "$or": [
                    {"refund_claimed_at": {"$exists": False}},
                    {"refund_claimed_at": {"$lt": stale_claim}},
                ],
            },
            {"refund_claimed_at": to_iso(now)},
        )
        if not claimed:
            return False  # another run is refunding it, or already did

        try:
            # Tied to this swap, so it is made at most once; a retry after a
            # refund that failed part way only finishes what's missing.
            await credit_service.refund_credits(
                user_id=buyer_id,
                amount=credits_required,
                transaction_type=TRANSACTION_TYPE_CREDIT_ADD,
                description=f"Credits refunded, swap expired with no pickup agreed: {item_title}",
                reference_id=_expiry_refund_reference(request_id),
            )
        except Exception:
            # Release the claim so the next run tries again.
            await swap_service.update_swap_request_where(
                request_id, {"status": EXPIRED}, unset_fields=["refund_claimed_at"]
            )
            raise

        await swap_service.update_swap_request_where(
            request_id,
            {"status": EXPIRED},
            {"refunded_at": to_iso(datetime.now())},
            ["refund_claimed_at"],
        )

    # 2. Put the item back on the app, now that the buyer has their credits.
    #    Only this swap's reservation is released, so a retry never frees an
    #    item a newer buyer has reserved since.
    if item_id and item:
        await storage_service.release_item_reservation(item_id, request_id)
    settled = await swap_service.update_swap_request_where(
        request_id,
        {"status": EXPIRED, "expiry_settled": False},
        {"expiry_settled": True, "relisted_at": to_iso(datetime.now())},
    )
    if not settled:
        return False

    # 3. Tell both people, once: only the call that settled it does.
    owner_id = swap.get("owner_id") or (item or {}).get("owner_id")
    messages = [(buyer_id, expired_notification(item_title, credits_required))]
    if owner_id:
        messages.append((owner_id, expired_notification(item_title, is_owner=True)))
    for user_id, message in messages:
        other_id = owner_id if user_id == buyer_id else buyer_id
        try:
            await notification_service.create_notification(
                user_id=user_id,
                event_type="swap_expired",
                request_id=request_id,
                item_id=item_id,
                message=message,
                metadata={
                    "item_title": item_title,
                    "other_user_id": other_id,
                    "status": EXPIRED,
                },
            )
        except Exception as exc:
            print(f"WARNING: swap {request_id} expired but notification failed: {exc}")

    # 4. Email both people, once, from the same call. The expiry is already
    #    saved and settled; the email functions log failures and never raise.
    #    With `defer` (a page request), they go out after the response.
    emails = [dict(recipient_id=buyer_id, item_title=item_title, is_owner=False, credits=credits_required)]
    if owner_id:
        emails.append(dict(recipient_id=owner_id, item_title=item_title, is_owner=True))
    for kwargs in emails:
        if defer:
            defer(activity_emails.send_swap_expired_email, **kwargs)
        else:
            await activity_emails.send_swap_expired_email(**kwargs)
    return True


async def _expire_due_swaps(now: datetime, defer: Optional[Callable] = None) -> List[str]:
    now_iso = to_iso(now)
    expired_ids = []
    due = await _find(
        {"status": APPROVED, "pickup_time": None, "pickup_by": {"$lt": now_iso}}
    )
    for swap in due:
        # Guarded: only if it is still approved, still has no accepted pickup
        # and its deadline has still passed. Got it, Doesn't match or an
        # accepted pickup that got there first wins.
        expired = await swap_service.update_swap_request_where(
            swap["id"],
            {"status": APPROVED, "pickup_time": None, "pickup_by": {"$lt": now_iso}},
            {
                "status": EXPIRED,
                "expired_at": now_iso,
                "expiry_settled": False,
            },
        )
        if expired:
            expired_ids.append(expired["id"])

    # Settle every expiry that isn't settled yet, including ones a previous
    # run started but couldn't finish.
    for swap in await _find({"status": EXPIRED, "expiry_settled": False}):
        try:
            await _settle_expiry(swap, now, defer)
        except Exception as exc:
            print(f"WARNING: could not settle expired swap {swap['id']}: {exc}")
    return expired_ids


async def _notify_overdue_swap(swap: Dict[str, Any], now_iso: str) -> bool:
    """Send the buyer their one overdue reminder. Returns True if sent.

    Everything that can fail before sending (the item lookup) happens before
    the reminder is marked sent, and the mark is undone if sending fails, so
    a failure leaves the reminder for the next run rather than losing it.
    """
    item = await storage_service.get_item(swap.get("item_id"))
    item_title = (item or {}).get("title", "your item")

    # Claim the reminder first, so a swap is only ever notified once.
    claimed = await swap_service.update_swap_request_where(
        swap["id"],
        {"status": APPROVED, "overdue_notified_at": None},
        {"overdue_notified_at": now_iso},
    )
    if not claimed:
        return False
    try:
        await notification_service.create_notification(
            user_id=swap.get("requester_id"),
            event_type="pickup_overdue",
            request_id=swap["id"],
            item_id=swap.get("item_id"),
            message=OVERDUE_TEXT.format(item=item_title),
            metadata={
                "item_title": item_title,
                "other_user_id": swap.get("owner_id"),
                "status": APPROVED,
            },
        )
    except BaseException:
        # Let the next run try again.
        await swap_service.update_swap_request_where(
            swap["id"], {"overdue_notified_at": now_iso}, unset_fields=["overdue_notified_at"]
        )
        raise
    return True


async def _notify_overdue_swaps(now: datetime) -> List[str]:
    now_iso = to_iso(now)
    notified = []
    due = await _find(
        {
            "status": APPROVED,
            "pickup_time": {"$exists": True},
            "pickup_by": {"$lt": now_iso},
            "overdue_notified_at": None,
        }
    )
    for swap in due:
        if not has_accepted_pickup(swap):
            continue
        try:
            if await _notify_overdue_swap(swap, now_iso):
                notified.append(swap["id"])
        except Exception as exc:
            print(f"WARNING: overdue reminder for swap {swap['id']} failed: {exc}")
    return notified


async def run_pickup_deadlines(
    now: Optional[datetime] = None, defer: Optional[Callable] = None
) -> Dict[str, List[str]]:
    """Do all deadline work as of `now`.

    - Expires approved swaps with no accepted pickup whose pickup_by has
      passed: refunds the buyer once and lists the item again.
    - Notifies the buyer once on approved swaps whose accepted pickup's
      pickup_by has passed. These stay approved, with the credits held.

    `defer`, when given (e.g. a request's background_tasks.add_task), takes
    the expiry emails instead of sending them here, so a page request that
    runs this lazily doesn't wait for email. The scheduled job sends them.

    Returns the ids it expired and notified.
    """
    now = now or datetime.now()
    await _backfill_missing_deadlines(now)
    expired = await _expire_due_swaps(now, defer)
    overdue = await _notify_overdue_swaps(now)
    return {"expired": expired, "overdue": overdue}


# ---- the deadline email ---------------------------------------------------------


async def _send_deadline_emails_for(swap: Dict[str, Any], now: datetime) -> bool:
    """Email the buyer and the owner of one swap, each once. Returns True when
    both have been emailed (now or on an earlier run).

    Each person has a claim (`deadline_emails.<role>.claimed_at`) and a
    delivery marker (`deadline_emails.<role>.sent_at`), set only after the
    email went out. The claim is a guarded write that also checks the swap is
    still approved, still has no accepted pickup and still has the deadline
    that was read, so an email never goes out for a swap that just got a
    pickup or a new deadline. A failed send gives the claim back; a run that
    stopped after claiming leaves a claim that the next run takes over once it
    is stale. deadline_email_sent_at is set only when both were delivered.
    """
    request_id = swap["id"]
    item_id = swap.get("item_id")
    item = await storage_service.get_item(item_id) if item_id else None
    item_title = (item or {}).get("title", "your item")
    owner_id = swap.get("owner_id") or (item or {}).get("owner_id")
    pickup_by = parse_time(swap.get("pickup_by"))
    plan = {
        "status": APPROVED,
        "pickup_time": None,
        "pickup_by": swap.get("pickup_by"),
        "deadline_email_sent_at": None,
    }
    recipients = [("buyer", swap.get("requester_id"), False)]
    if owner_id:
        recipients.append(("owner", owner_id, True))

    claim_iso = to_iso(now)
    stale_iso = to_iso(now - DEADLINE_EMAIL_CLAIM_TTL)
    for role, user_id, is_owner in recipients:
        claimed_field = f"deadline_emails.{role}.claimed_at"
        sent_field = f"deadline_emails.{role}.sent_at"
        claimed = await swap_service.update_swap_request_where(
            request_id,
            {
                **plan,
                sent_field: {"$exists": False},
                "$or": [
                    {claimed_field: {"$exists": False}},
                    {claimed_field: {"$lt": stale_iso}},
                ],
            },
            {claimed_field: claim_iso},
        )
        if not claimed:
            continue
        sent = await activity_emails.send_deadline_tomorrow_email(
            user_id,
            item_title,
            pickup_by,
            is_owner=is_owner,
            credits=swap.get("credits_required", 1.0),
        )
        if sent:
            await swap_service.update_swap_request_where(
                request_id, {claimed_field: claim_iso}, {sent_field: to_iso(now)}, [claimed_field]
            )
        else:
            await swap_service.update_swap_request_where(
                request_id, {claimed_field: claim_iso}, unset_fields=[claimed_field]
            )

    done = await swap_service.update_swap_request_where(
        request_id,
        {
            **plan,
            **{f"deadline_emails.{role}.sent_at": {"$exists": True} for role, _, _ in recipients},
        },
        {"deadline_email_sent_at": to_iso(now)},
    )
    return done is not None


async def run_deadline_emails(now: Optional[datetime] = None) -> List[str]:
    """Email both people on approved swaps with no accepted pickup whose
    pickup_by is less than 24 hours away. Once per swap. Run from the
    scheduled job, after the deadline check. Returns the ids fully emailed.
    """
    now = now or datetime.now()
    due = await _find(
        {
            "status": APPROVED,
            "pickup_time": None,
            "pickup_by": {"$gt": to_iso(now), "$lt": to_iso(now + DEADLINE_EMAIL_WINDOW)},
            "deadline_email_sent_at": None,
        }
    )
    emailed = []
    for swap in due:
        try:
            if await _send_deadline_emails_for(swap, now):
                emailed.append(swap["id"])
        except Exception as exc:
            print(f"WARNING: deadline email failed for swap {swap['id']}: {exc}")
    return emailed
