"""Pickup reminders: remind both people before an agreed pickup.

Two reminders per agreed pickup, to both people, by email and in-app:
- day before: at 6 PM the day before the pickup;
- hour before: one hour before the pickup.

Times are server time. A reminder whose moment had already passed when the
pickup was accepted is skipped. Reminders are tied to the pickup time they
were sent for (`reminders_sent.<kind> = pickup_time`), so a new pickup time
gets its own reminders, and running the job again never sends one twice.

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


def is_due(kind: str, swap: Dict[str, Any], now: datetime) -> bool:
    """Whether this reminder should go out now for the swap's current pickup."""
    pickup_time = parse_time(swap.get("pickup_time"))
    if pickup_time is None or swap.get("status") != APPROVED:
        return False
    if (swap.get("reminders_sent") or {}).get(kind) == swap.get("pickup_time"):
        return False
    start, end = reminder_window(kind, pickup_time)
    if not (start <= now < end):
        return False
    # Already past when the pickup was accepted: skip it.
    accepted_at = parse_time(swap.get("pickup_accepted_at"))
    if accepted_at is not None and accepted_at >= start:
        return False
    return True


def reminder_text(kind: str, clock: str, spot: str, other_name: str) -> str:
    if kind == DAY_BEFORE:
        return f"Pickup tomorrow at {clock}, {spot}, with {other_name}."
    return f"Pickup in 1 hour at {spot} with {other_name}."


def _name(user: Optional[dict]) -> str:
    if not user:
        return "the other person"
    return user.get("full_name") or user.get("username") or "the other person"


async def _send_reminder(swap: Dict[str, Any], kind: str) -> bool:
    """Send one reminder to both people. Returns True if sent.

    Everything that can fail before sending (looking up the item, the people
    and the conversation) happens before the reminder is marked sent, so a
    failure there leaves it for the next run. Once marked, a reminder is never
    sent a second time; a failed email or notification is logged, not retried.
    """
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

    claimed = await swap_service.update_swap_request_where(
        swap["id"],
        {
            "status": APPROVED,
            "pickup_time": pickup_time,
            f"reminders_sent.{kind}": {"$ne": pickup_time},
        },
        {f"reminders_sent.{kind}": pickup_time},
    )
    if not claimed:
        return False

    for user_id, other_id in ((buyer_id, owner_id), (owner_id, buyer_id)):
        other_name = _name(people.get(other_id))
        try:
            await notification_service.create_notification(
                user_id=user_id,
                event_type=EVENT_TYPE,
                request_id=swap["id"],
                item_id=swap.get("item_id"),
                message=reminder_text(kind, clock, spot, other_name),
                metadata={
                    "conversation_id": conversation["id"],
                    "other_user_id": other_id,
                    "item_title": item_title,
                    "reminder": kind,
                    "pickup_time": pickup_time,
                },
            )
        except Exception as exc:
            print(f"WARNING: pickup reminder notification for {user_id} failed: {exc}")
        await activity_emails.send_pickup_reminder_email(
            user_id, kind, item_title, clock, spot, other_name, conversation["id"]
        )
    return True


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

