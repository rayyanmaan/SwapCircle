"""Who acts next on a swap, for the swap progress tracker.

Worked out each time a swap is returned, from its status, `pickup_time` and
`open_pickup_proposal`; nothing is stored. The rows are checked top to bottom,
so an open suggestion on a swap that already has an agreed pickup asks for an
answer to the suggestion first.

| Swap                                         | next_actor          | next_action              |
|----------------------------------------------|---------------------|--------------------------|
| pending                                      | owner               | approve_or_decline       |
| approved, open suggestion it can still accept | whoever didn't make it | respond_to_pickup    |
| approved, no suggestion, no accepted pickup  | either              | suggest_pickup           |
| approved, accepted pickup                    | buyer               | confirm_or_decline_item  |
| any ended state                              | none                | none                     |

`next_actor` names a side of the swap ("owner", "buyer", "either" or "none"),
not a user id, so each person's app can say "Your turn" or "Waiting on ...".

A suggestion only asks for an answer while it can still be accepted: its card
exists and its time is in the future and no later than the latest pickup day
(the same rule as accepting it). Otherwise the swap reads as if there were no
open suggestion. The time is on the suggestion's message, so `next_step_for`
reads it; `next_step` takes the answer as `suggestion_open`.
"""

from datetime import datetime
from typing import Any, Dict, Optional

from bson import ObjectId

from database import connection
from services.pickup_deadline_service import (
    LATEST_PICKUP_AFTER_APPROVAL,
    has_accepted_pickup,
    parse_time,
)

OWNER = "owner"
BUYER = "buyer"
EITHER = "either"
NONE = "none"

APPROVE_OR_DECLINE = "approve_or_decline"
SUGGEST_PICKUP = "suggest_pickup"
RESPOND_TO_PICKUP = "respond_to_pickup"
CONFIRM_OR_DECLINE_ITEM = "confirm_or_decline_item"
NO_ACTION = "none"


def _id_key(value: Any) -> Optional[str]:
    """One form for a user id, so an ObjectId and its text compare equal."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return text.lower() if len(text) == 24 and ObjectId.is_valid(text) else text


def _answerer(swap: Dict[str, Any], owner_id: Optional[str]) -> str:
    """The side that didn't make the open pickup suggestion."""
    proposed_by = _id_key((swap.get("open_pickup_proposal") or {}).get("proposed_by"))
    if proposed_by and proposed_by == _id_key(swap.get("requester_id")):
        return OWNER
    if proposed_by and proposed_by == _id_key(owner_id or swap.get("owner_id")):
        return BUYER
    # A suggestion whose maker can't be placed: either of them can answer it.
    return EITHER


def _open_message_id(swap: Dict[str, Any]) -> Optional[str]:
    return (swap.get("open_pickup_proposal") or {}).get("message_id")


def next_step(
    swap: Dict[str, Any], owner_id: Optional[str] = None, suggestion_open: bool = True
) -> Dict[str, str]:
    """`next_actor` and `next_action` for this swap. `suggestion_open` says
    whether its open suggestion can still be accepted (see `next_step_for`)."""
    status = swap.get("status")
    if status == "pending":
        return {"next_actor": OWNER, "next_action": APPROVE_OR_DECLINE}
    if status == "approved":
        if _open_message_id(swap) and suggestion_open:
            return {"next_actor": _answerer(swap, owner_id), "next_action": RESPOND_TO_PICKUP}
        if has_accepted_pickup(swap):
            return {"next_actor": BUYER, "next_action": CONFIRM_OR_DECLINE_ITEM}
        return {"next_actor": EITHER, "next_action": SUGGEST_PICKUP}
    return {"next_actor": NONE, "next_action": NO_ACTION}


def _can_still_be_accepted(swap: Dict[str, Any], message: Optional[Dict[str, Any]], now: datetime) -> bool:
    """The time part of accepting a suggestion (see `pickup_service.accept_pickup`)."""
    moment = parse_time(((message or {}).get("pickup") or {}).get("time"))
    approved_at = parse_time(swap.get("approved_at"))
    if moment is None or approved_at is None:
        return False
    try:
        return now < moment <= approved_at + LATEST_PICKUP_AFTER_APPROVAL
    except TypeError:  # a time with an offset next to one without
        return False


async def next_step_for(
    swap: Dict[str, Any], owner_id: Optional[str] = None, now: Optional[datetime] = None
) -> Dict[str, str]:
    """`next_step`, after checking the open suggestion can still be accepted."""
    message_id = _open_message_id(swap)
    if swap.get("status") != "approved" or not message_id:
        return next_step(swap, owner_id)
    message = None
    if ObjectId.is_valid(str(message_id)):
        message = await connection.get_db()["messages"].find_one(
            {"_id": ObjectId(str(message_id))}, {"pickup": 1}
        )
    open_ = _can_still_be_accepted(swap, message, now or datetime.now())
    return next_step(swap, owner_id, suggestion_open=open_)
