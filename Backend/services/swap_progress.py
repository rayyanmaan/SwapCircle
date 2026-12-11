"""Who acts next on a swap, for the swap progress tracker.

Worked out each time a swap is returned, from its status, `pickup_time` and
`open_pickup_proposal`; nothing is stored. The rows are checked top to bottom,
so an open suggestion on a swap that already has an agreed pickup asks for an
answer to the suggestion first.

| Swap                                         | next_actor          | next_action              |
|----------------------------------------------|---------------------|--------------------------|
| pending                                      | owner               | approve_or_decline       |
| approved, open suggestion                    | whoever didn't make it | respond_to_pickup     |
| approved, no suggestion, no accepted pickup  | either              | suggest_pickup           |
| approved, accepted pickup                    | buyer               | confirm_or_decline_item  |
| any ended state                              | none                | none                     |

`next_actor` names a side of the swap ("owner", "buyer", "either" or "none"),
not a user id, so each person's app can say "Your turn" or "Waiting on ...".
"""

from typing import Any, Dict, Optional

from services.pickup_deadline_service import has_accepted_pickup

OWNER = "owner"
BUYER = "buyer"
EITHER = "either"
NONE = "none"

APPROVE_OR_DECLINE = "approve_or_decline"
SUGGEST_PICKUP = "suggest_pickup"
RESPOND_TO_PICKUP = "respond_to_pickup"
CONFIRM_OR_DECLINE_ITEM = "confirm_or_decline_item"
NO_ACTION = "none"


def _answerer(swap: Dict[str, Any], owner_id: Optional[str]) -> str:
    """The side that didn't make the open pickup suggestion."""
    proposed_by = (swap.get("open_pickup_proposal") or {}).get("proposed_by")
    if proposed_by and proposed_by == swap.get("requester_id"):
        return OWNER
    if proposed_by and proposed_by == (owner_id or swap.get("owner_id")):
        return BUYER
    # A suggestion whose maker can't be placed: either of them can answer it.
    return EITHER


def next_step(swap: Dict[str, Any], owner_id: Optional[str] = None) -> Dict[str, str]:
    """`next_actor` and `next_action` for this swap."""
    status = swap.get("status")
    if status == "pending":
        return {"next_actor": OWNER, "next_action": APPROVE_OR_DECLINE}
    if status == "approved":
        if (swap.get("open_pickup_proposal") or {}).get("message_id"):
            return {"next_actor": _answerer(swap, owner_id), "next_action": RESPOND_TO_PICKUP}
        if has_accepted_pickup(swap):
            return {"next_actor": BUYER, "next_action": CONFIRM_OR_DECLINE_ITEM}
        return {"next_actor": EITHER, "next_action": SUGGEST_PICKUP}
    return {"next_actor": NONE, "next_action": NO_ACTION}
