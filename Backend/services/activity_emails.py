"""Activity emails: tell people about new swap requests, new messages,
upcoming pickups and changes to their swaps.

One function per email. Each one is meant to run as a FastAPI background task,
so a slow or failing email never slows down or fails the request that caused
it. Everything goes out through dispatch_email (SMTP in production, logged in
development). Failures are logged and never raised.

Later email features add their functions here.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional

from config_defaults.settings import settings
from services import conversation_service, user_service
from services.email_dispatch import dispatch_email

log = logging.getLogger("swapcircle.activity_emails")

FOOTER = "You're getting this because you have a SwapCircle account."
MESSAGE_EMAIL_INTERVAL = timedelta(hours=1)
MESSAGE_EXCERPT_LENGTH = 140


def _name(user: Optional[dict]) -> str:
    if not user:
        return "Someone"
    return user.get("full_name") or user.get("username") or "Someone"


def _credits_phrase(amount) -> str:
    try:
        value = float(amount)
    except (TypeError, ValueError):
        return f"{amount} credits"
    text = str(int(value)) if value.is_integer() else f"{value:g}"
    return f"{text} credit" if text == "1" else f"{text} credits"


def _are(amount) -> str:
    return "is" if _credits_phrase(amount).endswith(" credit") else "are"


async def _send(to: Optional[str], subject: str, body: str) -> bool:
    """Send one email without blocking the server. Returns whether it went out."""
    if not to:
        log.warning("Activity email skipped, no address: %s", subject)
        return False
    try:
        # dispatch_email talks to SMTP synchronously; keep it off the event loop
        await asyncio.to_thread(dispatch_email, to, subject, body)
        return True
    except Exception as exc:
        log.error("Activity email failed to=%s subject=%s: %s", to, subject, exc)
        return False


_background_tasks: set = set()


def run_in_background(func, *args, **kwargs) -> None:
    """Start an email send without waiting for it, for code with no request's
    background tasks to hand it to. The task is kept until it finishes."""
    task = asyncio.get_running_loop().create_task(func(*args, **kwargs))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


def _link(path: str) -> str:
    return f"{settings.frontend_url}{path}"


# Where swap update emails point: open swaps, or History once a swap has ended.
SWAP_REQUESTS_PATH = "/profile?tab=swap-requests"
HISTORY_PATH = "/profile?tab=history"


# ---- the emails -------------------------------------------------------------


def new_request_email(buyer_name: str, item_title: str, credits) -> tuple:
    """Subject and body for a new swap request."""
    link = f"{settings.frontend_url}/profile?tab=swap-requests"
    subject = f"{buyer_name} wants your {item_title}"
    body = (
        f"{buyer_name} requested your {item_title} for {_credits_phrase(credits)}. "
        f"Open SwapCircle to approve or decline.\n"
        f"{link}\n\n"
        f"{FOOTER}"
    )
    return subject, body


def new_message_email(
    sender_name: str, item_title: str, message_body: str, conversation_id: str
) -> tuple:
    """Subject and body for a new chat message."""
    link = f"{settings.frontend_url}/messages/{conversation_id}"
    excerpt = message_body[:MESSAGE_EXCERPT_LENGTH]
    if len(message_body) > MESSAGE_EXCERPT_LENGTH:
        excerpt += "..."
    subject = f"New message about {item_title}"
    body = (
        f"{sender_name} sent you a message about {item_title}.\n\n"
        f"\"{excerpt}\"\n\n"
        f"{link}\n\n"
        f"{FOOTER}"
    )
    return subject, body


def pickup_day_before_email(
    item_title: str, clock: str, spot: str, other_name: str, conversation_id: str
) -> tuple:
    """Subject and body for the reminder at 6 PM the day before a pickup."""
    link = f"{settings.frontend_url}/messages/{conversation_id}"
    subject = f"Tomorrow at {clock}: picking up {item_title}"
    body = (
        f"Pickup tomorrow at {clock}, {spot}, with {other_name}, for {item_title}.\n"
        f"{link}\n\n"
        f"{FOOTER}"
    )
    return subject, body


def pickup_hour_before_email(
    item_title: str, clock: str, spot: str, other_name: str, conversation_id: str
) -> tuple:
    """Subject and body for the reminder one hour before a pickup."""
    link = f"{settings.frontend_url}/messages/{conversation_id}"
    subject = f"In 1 hour: {item_title} at {spot}"
    body = (
        f"Pickup in 1 hour at {spot} with {other_name}, at {clock}, for {item_title}.\n"
        f"{link}\n\n"
        f"{FOOTER}"
    )
    return subject, body


# ---- swap update emails -------------------------------------------------------


def request_approved_email(owner_name: str, item_title: str, credits, link: str) -> tuple:
    """Subject and body telling the buyer their request was approved."""
    subject = f"Your request for {item_title} was approved"
    body = (
        f"{owner_name} approved your request for {item_title}. "
        f"Your {_credits_phrase(credits)} {_are(credits)} on hold until you tap Got it at pickup. "
        f"Agree a pickup time and place with {owner_name}:\n"
        f"{link}\n\n"
        f"{FOOTER}"
    )
    return subject, body


def request_declined_email(owner_name: str, item_title: str, credits) -> tuple:
    """Subject and body telling the buyer the owner declined their request."""
    subject = f"Your request for {item_title} was declined"
    body = (
        f"{owner_name} declined your request for {item_title}. "
        f"Your {_credits_phrase(credits)} {_are(credits)} back.\n"
        f"{_link(HISTORY_PATH)}\n\n"
        f"{FOOTER}"
    )
    return subject, body


def credits_released_email(buyer_name: str, item_title: str, credits) -> tuple:
    """Subject and body telling the owner the buyer tapped Got it."""
    subject = f"You received {_credits_phrase(credits)} for {item_title}"
    body = (
        f"{buyer_name} tapped Got it for {item_title}, so the "
        f"{_credits_phrase(credits)} {_are(credits)} now yours.\n"
        f"{_link(HISTORY_PATH)}\n\n"
        f"{FOOTER}"
    )
    return subject, body


def declined_at_pickup_email(
    buyer_name: str, item_title: str, reason_text: str, note: Optional[str] = None
) -> tuple:
    """Subject and body telling the owner the buyer declined at pickup."""
    subject = f"{buyer_name} declined {item_title} at pickup"
    note_line = f"\n\"{note}\"" if note else ""
    body = (
        f"{buyer_name} declined {item_title} at pickup. Reason: {reason_text}.{note_line}\n"
        f"Your item is listed again.\n"
        f"{_link(HISTORY_PATH)}\n\n"
        f"{FOOTER}"
    )
    return subject, body


def swap_expired_email(item_title: str, is_owner: bool, credits=None) -> tuple:
    """Subject and body telling one person their swap expired."""
    subject = f"Your swap for {item_title} expired"
    outcome = (
        "Your item is listed again."
        if is_owner
        else f"Your {_credits_phrase(credits)} {_are(credits)} back."
    )
    body = (
        f"Your swap for {item_title} expired because no pickup was agreed in time. "
        f"{outcome}\n"
        f"{_link(HISTORY_PATH)}\n\n"
        f"{FOOTER}"
    )
    return subject, body


def _when(moment: datetime) -> str:
    """"2:00 PM on Thu 14 Jan"."""
    hour = moment.hour % 12 or 12
    meridiem = "AM" if moment.hour < 12 else "PM"
    return f"{hour}:{moment:%M} {meridiem} on {moment:%a} {moment.day} {moment:%b}"


def deadline_tomorrow_email(
    item_title: str, pickup_by: datetime, is_owner: bool, credits=None
) -> tuple:
    """Subject and body telling one person to agree a pickup before the swap expires."""
    subject = f"Agree a pickup for {item_title} by tomorrow"
    outcome = (
        "your item is listed again"
        if is_owner
        else f"your {_credits_phrase(credits)} come{'s' if _are(credits) == 'is' else ''} back"
    )
    body = (
        f"No pickup is agreed for {item_title} yet. If you don't agree one by "
        f"{_when(pickup_by)}, the swap expires and {outcome}. "
        f"Suggest a time and place in the chat.\n"
        f"{_link(SWAP_REQUESTS_PATH)}\n\n"
        f"{FOOTER}"
    )
    return subject, body


# ---- background tasks ---------------------------------------------------------


async def send_new_request_email(
    owner_id: str, buyer_id: str, item_title: str, credits
) -> bool:
    """Email the item owner that a buyer requested their item."""
    try:
        owner = await user_service.get_user_by_id(owner_id)
        buyer = await user_service.get_user_by_id(buyer_id)
        subject, body = new_request_email(_name(buyer), item_title, credits)
        return await _send((owner or {}).get("email"), subject, body)
    except Exception as exc:
        log.error("New request email failed for owner %s: %s", owner_id, exc)
        return False


async def send_new_message_email(
    conversation_id: str,
    recipient_id: str,
    sender_id: str,
    item_title: str,
    message_body: str,
) -> bool:
    """Email the recipient of a new message, at most once an hour per conversation.

    The hourly slot is claimed with one guarded write before sending, so a
    burst of messages sends a single email.
    """
    try:
        now = datetime.now()
        claimed = await conversation_service.claim_email_slot(
            conversation_id,
            recipient_id,
            now=now.isoformat(timespec="microseconds"),
            not_since=(now - MESSAGE_EMAIL_INTERVAL).isoformat(timespec="microseconds"),
        )
        if not claimed:
            return False
        recipient = await user_service.get_user_by_id(recipient_id)
        sender = await user_service.get_user_by_id(sender_id)
        subject, body = new_message_email(
            _name(sender), item_title, message_body, conversation_id
        )
        return await _send((recipient or {}).get("email"), subject, body)
    except Exception as exc:
        log.error("New message email failed for %s: %s", recipient_id, exc)
        return False


async def send_pickup_reminder_email(
    recipient_id: str,
    kind: str,
    item_title: str,
    clock: str,
    spot: str,
    other_name: str,
    conversation_id: str,
) -> bool:
    """Email one person a pickup reminder. kind is "day_before" or "hour_before"."""
    try:
        build = pickup_day_before_email if kind == "day_before" else pickup_hour_before_email
        recipient = await user_service.get_user_by_id(recipient_id)
        subject, body = build(item_title, clock, spot, other_name, conversation_id)
        return await _send((recipient or {}).get("email"), subject, body)
    except Exception as exc:
        log.error("Pickup reminder email failed for %s: %s", recipient_id, exc)
        return False


async def send_request_approved_email(
    buyer_id: str, owner_id: str, item_id: str, item_title: str, credits
) -> bool:
    """Email the buyer that the owner approved their request.

    Links to their conversation about the item, or to the item if they
    haven't started one.
    """
    try:
        buyer = await user_service.get_user_by_id(buyer_id)
        owner = await user_service.get_user_by_id(owner_id)
        conversation = await conversation_service.find_conversation(item_id, buyer_id)
        path = f"/messages/{conversation['id']}" if conversation else f"/product/{item_id}"
        subject, body = request_approved_email(_name(owner), item_title, credits, _link(path))
        return await _send((buyer or {}).get("email"), subject, body)
    except Exception as exc:
        log.error("Request approved email failed for buyer %s: %s", buyer_id, exc)
        return False


async def send_request_declined_email(
    buyer_id: str, owner_id: str, item_title: str, credits
) -> bool:
    """Email the buyer that the owner declined their request."""
    try:
        buyer = await user_service.get_user_by_id(buyer_id)
        owner = await user_service.get_user_by_id(owner_id)
        subject, body = request_declined_email(_name(owner), item_title, credits)
        return await _send((buyer or {}).get("email"), subject, body)
    except Exception as exc:
        log.error("Request declined email failed for buyer %s: %s", buyer_id, exc)
        return False


async def send_credits_released_email(
    owner_id: str, buyer_id: str, item_title: str, credits
) -> bool:
    """Email the owner that the buyer tapped Got it and the credits are theirs."""
    try:
        owner = await user_service.get_user_by_id(owner_id)
        buyer = await user_service.get_user_by_id(buyer_id)
        subject, body = credits_released_email(_name(buyer), item_title, credits)
        return await _send((owner or {}).get("email"), subject, body)
    except Exception as exc:
        log.error("Credits released email failed for owner %s: %s", owner_id, exc)
        return False


async def send_declined_at_pickup_email(
    owner_id: str,
    buyer_id: str,
    item_title: str,
    reason_text: str,
    note: Optional[str] = None,
) -> bool:
    """Email the owner that the buyer declined the item at pickup, with the reason."""
    try:
        owner = await user_service.get_user_by_id(owner_id)
        buyer = await user_service.get_user_by_id(buyer_id)
        subject, body = declined_at_pickup_email(_name(buyer), item_title, reason_text, note)
        return await _send((owner or {}).get("email"), subject, body)
    except Exception as exc:
        log.error("Declined at pickup email failed for owner %s: %s", owner_id, exc)
        return False


async def send_swap_expired_email(
    recipient_id: str, item_title: str, is_owner: bool, credits=None
) -> bool:
    """Email the buyer (credits back) or the owner (item listed again) that
    their swap expired."""
    try:
        recipient = await user_service.get_user_by_id(recipient_id)
        subject, body = swap_expired_email(item_title, is_owner, credits)
        return await _send((recipient or {}).get("email"), subject, body)
    except Exception as exc:
        log.error("Swap expired email failed for %s: %s", recipient_id, exc)
        return False


async def send_deadline_tomorrow_email(
    recipient_id: str, item_title: str, pickup_by: datetime, is_owner: bool, credits=None
) -> bool:
    """Email one person that their swap expires within a day unless a pickup is agreed."""
    try:
        recipient = await user_service.get_user_by_id(recipient_id)
        subject, body = deadline_tomorrow_email(item_title, pickup_by, is_owner, credits)
        return await _send((recipient or {}).get("email"), subject, body)
    except Exception as exc:
        log.error("Deadline email failed for %s: %s", recipient_id, exc)
        return False
