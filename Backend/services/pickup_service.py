"""Pickup card: two people agree when and where to meet, inside their chat.

A suggestion is a `pickup_proposal` message with
`pickup { time, spot, note, status, proposed_by, swap_id }`. The swap keeps:

- `open_pickup_proposal { message_id, proposed_by }`: the one suggestion
  that can still be accepted. A new suggestion from either person replaces it.
- `pickup_time`, `pickup_spot`, `pickup_note` and `accepted_pickup_message_id`
  once a suggestion is accepted. Accepting moves `pickup_by` to 1 day after
  the pickup time (the pickup deadline rule).

The swap is the source of truth for which card is open or accepted; the
status stored on each message follows it.
"""

from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from config_defaults.pickup_spots import pickup_spots_for
from database import connection
from models.swap_request_model import SwapRequestStatus
from services import (
    activity_emails,
    conversation_service,
    pickup_deadline_service,
    swap_progress,
    swap_service,
)
from services.pickup_deadline_service import (
    LATEST_PICKUP_AFTER_APPROVAL,
    parse_time,
    pickup_by_for_accepted_pickup,
    to_iso,
)

APPROVED = SwapRequestStatus.APPROVED.value

PICKUP_NOTE_MAX_LENGTH = 140

STATUS_SUGGESTED = "suggested"
STATUS_ACCEPTED = "accepted"
STATUS_REPLACED = "replaced"

TOO_LATE = "Pick a time within 7 days of approval."
IN_THE_PAST = "Pick a time in the future."
RETRY_KEY_CONFLICT = conversation_service.RETRY_KEY_CONFLICT
NO_APPROVED_SWAP = "Pickups can only be arranged for an approved swap between you two."
NOT_OPEN = "This suggestion was already accepted or replaced."


class PickupError(Exception):
    """A pickup request that can't go ahead; status_code is the HTTP status."""

    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def format_pickup_time(moment: datetime) -> str:
    """"Thu 14 Jan, 2:00 PM" (server time)."""
    hour = moment.hour % 12 or 12
    meridiem = "AM" if moment.hour < 12 else "PM"
    return f"{moment:%a} {moment.day} {moment:%b}, {hour}:{moment:%M} {meridiem}"


def pickup_line(moment: datetime, spot: str) -> str:
    """"Thu 14 Jan, 2:00 PM, Library entrance\""""
    return f"{format_pickup_time(moment)}, {spot}"


def latest_pickup_time(swap: Dict[str, Any]) -> Optional[datetime]:
    approved_at = parse_time(swap.get("approved_at"))
    return approved_at + LATEST_PICKUP_AFTER_APPROVAL if approved_at else None


async def find_swap_for_conversation(conversation: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The newest swap between this conversation's two people on its item."""
    cursor = connection.get_db()["swap_requests"].find(
        {"item_id": conversation.get("item_id"), "requester_id": conversation.get("buyer_id")}
    )
    swaps = [swap_service._convert_id(s) for s in await cursor.to_list(length=None)]
    owner_id = conversation.get("owner_id")
    swaps = [s for s in swaps if not s.get("owner_id") or s.get("owner_id") == owner_id]
    if not swaps:
        return None
    return max(swaps, key=lambda s: str(s.get("approved_at") or s.get("created_at") or ""))


async def _approved_swap_or_error(conversation: Dict[str, Any]) -> Dict[str, Any]:
    # Expire anything past its deadline first, so an expired swap can't get a pickup.
    try:
        await pickup_deadline_service.run_pickup_deadlines(
            defer=activity_emails.run_in_background
        )
    except Exception as exc:
        print(f"WARNING: pickup deadline check failed: {exc}")
    swap = await find_swap_for_conversation(conversation)
    if not swap or swap.get("status") != APPROVED:
        raise PickupError(400, NO_APPROVED_SWAP)
    return swap


def check_pickup_time(swap: Dict[str, Any], moment: datetime, now: datetime) -> None:
    """The deadline rule: in the future and no later than 7 days after approval."""
    if moment <= now:
        raise PickupError(400, IN_THE_PAST)
    latest = latest_pickup_time(swap)
    if latest is None or moment > latest:
        raise PickupError(400, TOO_LATE)


async def swap_summary(
    swap: Optional[Dict[str, Any]], owner_id: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """What the chat needs to know about the swap to show pickup cards.
    `owner_id` is the conversation's owner, for swaps that don't store one."""
    if not swap:
        return None
    latest = latest_pickup_time(swap)
    return {
        "id": swap.get("id"),
        "status": swap.get("status"),
        # The tracker at the top of the conversation
        "overdue": pickup_deadline_service.is_overdue(swap),
        **await swap_progress.next_step_for(swap, owner_id),
        "approved_at": swap.get("approved_at"),
        "pickup_by": swap.get("pickup_by"),
        "pickup_time": swap.get("pickup_time"),
        "pickup_spot": swap.get("pickup_spot"),
        "pickup_note": swap.get("pickup_note"),
        "open_pickup_proposal": swap.get("open_pickup_proposal"),
        "accepted_pickup_message_id": swap.get("accepted_pickup_message_id"),
        "latest_pickup_time": to_iso(latest) if latest else None,
    }


async def _take_open_slot(swap_id: str, message_id: str, proposed_by: str) -> Tuple[bool, Optional[str]]:
    """Make message_id the swap's one open suggestion.

    Compare-and-swap on the current open suggestion, so two suggestions at
    once each replace exactly the one before them. Returns (ok, previous id).
    """
    for _ in range(5):
        current = await swap_service.get_swap_request(swap_id)
        if not current or current.get("status") != APPROVED:
            return False, None
        previous = (current.get("open_pickup_proposal") or {}).get("message_id")
        updated = await swap_service.update_swap_request_where(
            swap_id,
            {"status": APPROVED, "open_pickup_proposal.message_id": previous},
            {"open_pickup_proposal": {"message_id": message_id, "proposed_by": proposed_by}},
        )
        if updated:
            return True, previous
    raise RuntimeError("Could not save the suggestion. Please try again.")


async def _is_superseded(conversation_id: str, message: Dict[str, Any], swap: Dict[str, Any]) -> bool:
    """Whether a newer suggestion than message is open or accepted on the swap."""
    for other_id in (
        (swap.get("open_pickup_proposal") or {}).get("message_id"),
        swap.get("accepted_pickup_message_id"),
    ):
        if not other_id or other_id == message["id"]:
            continue
        other = await conversation_service.find_message(conversation_id, other_id)
        if other and (other.get("created_at") or "") > (message.get("created_at") or ""):
            return True
    return False


async def _open_suggestion(
    conversation: Dict[str, Any], swap_id: str, message: Dict[str, Any], user_id: str
) -> Dict[str, Any]:
    """Make a stored card the swap's open suggestion and retire the one before it.

    The card is stored first, so a failure before this point leaves the
    previous suggestion open and acceptable. Returns the updated swap.
    """
    ok, previous = await _take_open_slot(swap_id, message["id"], user_id)
    if not ok:
        await _mark_replaced(conversation["id"], message["id"])
        raise PickupError(400, NO_APPROVED_SWAP)
    if previous and previous != message["id"]:
        await _mark_replaced(conversation["id"], previous)
    return await swap_service.get_swap_request(swap_id)


async def _mark_replaced(conversation_id: str, message_id: str) -> None:
    await conversation_service.update_message_where(
        conversation_id,
        message_id,
        {"pickup.status": STATUS_SUGGESTED},
        {"pickup.status": STATUS_REPLACED},
    )


async def _finish_retry(
    conversation: Dict[str, Any], existing: Dict[str, Any], user_id: str, now: datetime
) -> Tuple[Dict[str, Any], bool, Dict[str, Any]]:
    """A retry of a suggestion that was already stored.

    If an earlier try stored the card but stopped before making it the open
    suggestion, finish that now, unless a newer suggestion has come in since.
    Otherwise return the card as it is.
    """
    swap = await find_swap_for_conversation(conversation)
    pickup = existing.get("pickup") or {}
    unfinished = (
        swap is not None
        and pickup.get("status") == STATUS_SUGGESTED
        and pickup.get("swap_id") == swap["id"]
        and (swap.get("open_pickup_proposal") or {}).get("message_id") != existing["id"]
        and swap.get("accepted_pickup_message_id") != existing["id"]
    )
    if not unfinished:
        return existing, False, swap
    if await _is_superseded(conversation["id"], existing, swap):
        await _mark_replaced(conversation["id"], existing["id"])
        return await conversation_service.find_message(conversation["id"], existing["id"]), False, swap

    swap = await _approved_swap_or_error(conversation)
    moment = parse_time(pickup.get("time"))
    if moment is None:
        raise PickupError(400, NOT_OPEN)
    check_pickup_time(swap, moment, now)
    swap = await _open_suggestion(conversation, swap["id"], existing, user_id)
    return existing, False, swap


async def suggest_pickup(
    conversation: Dict[str, Any],
    user_id: str,
    moment: datetime,
    spot: str,
    note: Optional[str],
    university: Optional[str],
    client_message_id: Optional[str] = None,
    now: Optional[datetime] = None,
) -> Tuple[Dict[str, Any], bool, Dict[str, Any]]:
    """Suggest a pickup. Returns (message, created, swap)."""
    now = now or datetime.now()

    if client_message_id:
        existing = await conversation_service.find_by_client_message_id(
            conversation["id"], client_message_id
        )
        if existing:
            _check_retry_key(existing, user_id)
            return await _finish_retry(conversation, existing, user_id, now)

    swap = await _approved_swap_or_error(conversation)
    check_pickup_time(swap, moment, now)
    if spot not in pickup_spots_for(university):
        raise PickupError(400, "Pick a spot from the list.")

    try:
        message, created = await conversation_service.send_message(
            conversation,
            user_id,
            f"Pickup: {pickup_line(moment, spot)}",
            client_message_id=client_message_id,
            message_type=conversation_service.MESSAGE_TYPE_PICKUP_PROPOSAL,
            extra_fields={
                "pickup": {
                    "time": to_iso(moment),
                    "spot": spot,
                    "note": note,
                    "status": STATUS_SUGGESTED,
                    "proposed_by": user_id,
                    "swap_id": swap["id"],
                }
            },
        )
    except conversation_service.RetryKeyConflict as exc:
        raise PickupError(409, RETRY_KEY_CONFLICT) from exc
    if not created:
        # The same retry arrived twice at once and the other one stored it
        return await _finish_retry(conversation, message, user_id, now)

    swap = await _open_suggestion(conversation, swap["id"], message, user_id)
    return message, created, swap


def _check_retry_key(message: Dict[str, Any], user_id: str) -> None:
    try:
        conversation_service.check_retry_key(
            message, user_id, conversation_service.MESSAGE_TYPE_PICKUP_PROPOSAL
        )
    except conversation_service.RetryKeyConflict as exc:
        raise PickupError(409, RETRY_KEY_CONFLICT) from exc


async def accept_pickup(
    conversation: Dict[str, Any],
    user_id: str,
    message_id: str,
    now: Optional[datetime] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any], bool]:
    """Accept a suggestion. Returns (message, swap, newly_accepted)."""
    now = now or datetime.now()
    message = await conversation_service.find_message(conversation["id"], message_id)
    if not message or message.get("type") != conversation_service.MESSAGE_TYPE_PICKUP_PROPOSAL:
        raise PickupError(404, "suggestion not found")
    pickup = message.get("pickup") or {}
    if pickup.get("proposed_by") == user_id:
        raise PickupError(403, "You can't accept your own suggestion.")

    swap = await find_swap_for_conversation(conversation)

    # Accepted already, but the card's status didn't catch up (an earlier
    # accept stopped part way): finish it. Otherwise it's already accepted.
    if swap and swap.get("accepted_pickup_message_id") == message_id:
        if pickup.get("status") == STATUS_SUGGESTED:
            await _settle_accepted_card(conversation["id"], message_id, None)
            return (
                await conversation_service.find_message(conversation["id"], message_id),
                swap,
                False,
            )
        raise PickupError(400, NOT_OPEN)

    swap = await _approved_swap_or_error(conversation)
    if pickup.get("status") != STATUS_SUGGESTED or (
        (swap.get("open_pickup_proposal") or {}).get("message_id") != message_id
    ):
        raise PickupError(400, NOT_OPEN)

    moment = parse_time(pickup.get("time"))
    if moment is None:
        raise PickupError(400, NOT_OPEN)
    check_pickup_time(swap, moment, now)

    previous_accepted = swap.get("accepted_pickup_message_id")
    accepted = await swap_service.update_swap_request_where(
        swap["id"],
        {
            "status": APPROVED,
            "open_pickup_proposal.message_id": message_id,
            # Never revive a swap whose no-pickup deadline has already passed.
            "$or": [
                {"pickup_time": {"$ne": None}},
                {"pickup_by": {"$gt": to_iso(now)}},
            ],
        },
        {
            "pickup_time": to_iso(moment),
            "pickup_spot": pickup.get("spot"),
            "pickup_note": pickup.get("note"),
            "pickup_by": to_iso(pickup_by_for_accepted_pickup(moment)),
            "accepted_pickup_message_id": message_id,
            "pickup_accepted_at": to_iso(now),
        },
        # A new pickup time gets its own overdue reminder.
        unset_fields=["open_pickup_proposal", "overdue_notified_at"],
    )
    if not accepted:
        raise PickupError(400, NOT_OPEN)

    await _settle_accepted_card(conversation["id"], message_id, previous_accepted)
    return (
        await conversation_service.find_message(conversation["id"], message_id),
        accepted,
        True,
    )


async def _settle_accepted_card(
    conversation_id: str, message_id: str, previous_accepted: Optional[str]
) -> None:
    await conversation_service.update_message_where(
        conversation_id, message_id, {"pickup.status": STATUS_SUGGESTED}, {"pickup.status": STATUS_ACCEPTED}
    )
    if previous_accepted and previous_accepted != message_id:
        await conversation_service.update_message_where(
            conversation_id,
            previous_accepted,
            {"pickup.status": STATUS_ACCEPTED},
            {"pickup.status": STATUS_REPLACED},
        )
