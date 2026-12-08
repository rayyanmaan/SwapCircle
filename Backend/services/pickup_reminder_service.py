"""Pickup reminders: remind both people before an agreed pickup.

Two reminders per agreed pickup, to both people, by email and in-app:
- day before: at 6 PM the day before the pickup;
- hour before: one hour before the pickup.

Times are server time. A reminder whose moment had already passed when the
pickup was accepted is skipped.

Reminders are tied to the accepted pickup they were sent for: its card's id
(`accepted_pickup_message_id`), or the pickup time if there is none. A new
pickup, even at the same time with a new spot, gets its own reminders.

Each delivery (one person, one channel) is claimed on its own with a guarded
write, and the claim is undone if that delivery fails, so a later run retries
only what is missing and never repeats what went out. When all four are done,
`reminders_sent.<kind>` is set to the pickup's key.

`run_due_reminders(now)` does the work; the scheduler calls it every 15 minutes.
"""

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from database import connection
from models.swap_request_model import SwapRequestStatus
from services import (
    activity_emails,
    conversation_service,
    notification_service,
    storage_service,
    swap_service,
    user_service,
)
from services.pickup_deadline_service import parse_time

APPROVED = SwapRequestStatus.APPROVED.value

DAY_BEFORE = "day_before"
HOUR_BEFORE = "hour_before"
KINDS = (DAY_BEFORE, HOUR_BEFORE)
DAY_BEFORE_HOUR = 18  # 6 PM

EVENT_TYPE = "pickup_reminder"


def clock_text(moment: datetime) -> str:
    """"2:00 PM"."""
    hour = moment.hour % 12 or 12
    meridiem = "AM" if moment.hour < 12 else "PM"
    return f"{hour}:{moment:%M} {meridiem}"


def reminder_window(kind: str, pickup_time: datetime) -> Tuple[datetime, datetime]:
    """When a reminder may go out: from its moment until it would no longer be true.

    The day-before reminder says "tomorrow", so it can only go out before the
    pickup day starts. The hour-before reminder can go out until the pickup.
    """
    if kind == DAY_BEFORE:
        pickup_day = pickup_time.replace(hour=0, minute=0, second=0, microsecond=0)
        return pickup_day - timedelta(days=1) + timedelta(hours=DAY_BEFORE_HOUR), pickup_day
    return pickup_time - timedelta(hours=1), pickup_time


def plan_key(swap: Dict[str, Any]) -> Optional[str]:
    """What a reminder is tied to: the accepted pickup's card, else its time."""
    return swap.get("accepted_pickup_message_id") or swap.get("pickup_time")


def is_due(kind: str, swap: Dict[str, Any], now: datetime) -> bool:
    """Whether this reminder should go out now for the swap's current pickup."""
    pickup_time = parse_time(swap.get("pickup_time"))
    if pickup_time is None or swap.get("status") != APPROVED:
        return False
    if (swap.get("reminders_sent") or {}).get(kind) == plan_key(swap):
        return False
    start, end = reminder_window(kind, pickup_time)
    if not (start <= now < end):
        return False
    # Already past when the pickup was accepted: skip it. Accepted exactly at
    # the reminder's moment is not past.
    accepted_at = parse_time(swap.get("pickup_accepted_at"))
    if accepted_at is not None and accepted_at > start:
        return False
    return True


def reminder_text(kind: str, clock: str, spot: str, other_name: str, item_title: str) -> str:
    if kind == DAY_BEFORE:
        return f"Pickup tomorrow at {clock}, {spot}, with {other_name}, for {item_title}."
    return f"Pickup in 1 hour ({clock}) at {spot} with {other_name}, for {item_title}."


def _name(user: Optional[dict]) -> str:
    if not user:
        return "the other person"
    return user.get("full_name") or user.get("username") or "the other person"


def _plan_conditions(swap: Dict[str, Any]) -> Dict[str, Any]:
    """The pickup exactly as it was read. A guarded write with these fails if
    the pickup changed in the meantime (a new time, spot or accepted card)."""
    return {
        "status": APPROVED,
        "pickup_time": swap.get("pickup_time"),
        "pickup_spot": swap.get("pickup_spot"),
        "accepted_pickup_message_id": swap.get("accepted_pickup_message_id"),
        "pickup_accepted_at": swap.get("pickup_accepted_at"),
    }


async def _deliver_once(swap: Dict[str, Any], path: str, key: str, deliver) -> bool:
    """Claim one delivery, make it, and undo the claim if it fails.

    Returns True if it was delivered in this call.
    """
    claimed = await swap_service.update_swap_request_where(
        swap["id"], {**_plan_conditions(swap), path: {"$ne": key}}, {path: key}
    )
    if not claimed:
        return False  # already delivered, or the pickup changed
    try:
        delivered = await deliver()
    except Exception as exc:
        print(f"WARNING: pickup reminder {path} failed: {exc}")
        delivered = False
    if not delivered:
        await swap_service.update_swap_request_where(
            swap["id"], {path: key}, unset_fields=[path]
        )
    return bool(delivered)


async def _send_reminder(swap: Dict[str, Any], kind: str) -> bool:
    """Send one reminder to both people, by email and in-app.

    Looks up the item, the people and the conversation first, so a failure
    there sends nothing and leaves it for the next run. Then each delivery
    goes out at most once (see _deliver_once). Returns True once all four
    deliveries are done and the reminder is marked sent by this call.
    """
    key = plan_key(swap)
    pickup_time = swap["pickup_time"]
    moment = parse_time(pickup_time)
    buyer_id, owner_id = swap.get("requester_id"), swap.get("owner_id")
    item = await storage_service.get_item(swap.get("item_id"))
    item_title = (item or {}).get("title") or "your item"
    people = {
        buyer_id: await user_service.get_user_by_id(buyer_id),
        owner_id: await user_service.get_user_by_id(owner_id),
    }
    conversation = await conversation_service.open_conversation(
        swap.get("item_id"), owner_id, buyer_id
    )
    spot = swap.get("pickup_spot") or "the agreed spot"
    clock = clock_text(moment)

    paths = []
    for user_id, other_id in ((buyer_id, owner_id), (owner_id, buyer_id)):
        other_name = _name(people.get(other_id))

        async def in_app(user_id=user_id, other_id=other_id, other_name=other_name):
            await notification_service.create_notification(
                user_id=user_id,
                event_type=EVENT_TYPE,
                request_id=swap["id"],
                item_id=swap.get("item_id"),
                message=reminder_text(kind, clock, spot, other_name, item_title),
                metadata={
                    "conversation_id": conversation["id"],
                    "other_user_id": other_id,
                    "item_title": item_title,
                    "reminder": kind,
                    "pickup_time": pickup_time,
                },
            )
            return True

        async def email(user_id=user_id, other_name=other_name):
            return await activity_emails.send_pickup_reminder_email(
                user_id, kind, item_title, clock, spot, other_name, conversation["id"]
            )

        for channel, deliver in (("app", in_app), ("email", email)):
            path = f"reminder_deliveries.{kind}.{user_id}.{channel}"
            paths.append(path)
            await _deliver_once(swap, path, key, deliver)

    # Mark it sent once every delivery is done (this run or an earlier one).
    return bool(
        await swap_service.update_swap_request_where(
            swap["id"],
            {
                **_plan_conditions(swap),
                **{path: key for path in paths},
                f"reminders_sent.{kind}": {"$ne": key},
            },
            {f"reminders_sent.{kind}": key},
        )
    )


async def run_due_reminders(now: Optional[datetime] = None) -> List[Tuple[str, str]]:
    """Send every reminder that is due as of `now`, each once.

    Returns (swap id, kind) for each reminder sent.
    """
    now = now or datetime.now()
    cursor = connection.get_db()["swap_requests"].find(
        {"status": APPROVED, "pickup_time": {"$exists": True}}
    )
    swaps = [swap_service._convert_id(doc) for doc in await cursor.to_list(length=None)]
    sent = []
    for swap in swaps:
        for kind in KINDS:
            if not is_due(kind, swap, now):
                continue
            try:
                if await _send_reminder(swap, kind):
                    sent.append((swap["id"], kind))
            except Exception as exc:
                print(f"WARNING: {kind} pickup reminder for swap {swap['id']} failed: {exc}")
    return sent

