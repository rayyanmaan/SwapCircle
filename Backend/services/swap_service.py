"""Swap request service for managing swap requests and approvals using MongoDB.

Stores swap requests in MongoDB `swap_requests` collection with support for async operations.
"""

from typing import Dict, Any, List, Optional
from bson import ObjectId
from datetime import datetime, timezone
from database.connection import get_db
from models.swap_request_model import ACTIVE_SWAP_STATUSES, ENDED_SWAP_STATUSES


async def ensure_swap_indexes() -> None:
    """Create indexes on the swap_requests collection (idempotent)."""
    try:
        col = get_db()["swap_requests"]
        # The pickup deadline check finds approved swaps by their deadline.
        await col.create_index([("status", 1), ("pickup_by", 1)])
        # A profile counts and lists completed swaps on both sides.
        await col.create_index([("status", 1), ("requester_id", 1)])
        await col.create_index([("status", 1), ("owner_id", 1)])
    except Exception as exc:
        print(f"[swap_service] ensure_swap_indexes failed (non-fatal): {exc}")


def _get_db_optional():
    """Return database handle or None if not connected."""
    try:
        return get_db()
    except RuntimeError:
        return None


def _convert_id(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Convert MongoDB _id to id for API compatibility."""
    if doc is None:
        return None
    if "_id" in doc:
        doc["id"] = str(doc["_id"])
        del doc["_id"]
    return doc


def _completed_by(user_id: str) -> Dict[str, Any]:
    """Completed swaps where this person was the buyer or the owner. The owner
    side reads `owner_id` on the request (stored since creation, and added to
    older requests by scripts/backfill_swap_owner_id.py)."""
    return {"status": "completed", "$or": [{"requester_id": user_id}, {"owner_id": user_id}]}


def _completed_order(swap: Dict[str, Any]) -> tuple:
    """Newest completed first, by the actual moment. completed_at is an ISO
    string on new swaps but may be a datetime, carry a UTC offset, or be
    missing on older ones. A time without an offset is the server's local
    time (it is written with datetime.now()). Unreadable times sort last."""
    when = swap.get("completed_at") or swap.get("updated_at") or swap.get("created_at")
    if isinstance(when, str):
        try:
            when = datetime.fromisoformat(when.strip().replace("Z", "+00:00"))
        except ValueError:
            when = None
    if isinstance(when, datetime):
        moment = when.astimezone(timezone.utc).timestamp()
    else:
        moment = float("-inf")
    return (moment, str(swap.get("_id") or swap.get("id") or ""))


async def count_completed_swaps(user_id: str) -> int:
    """How many swaps this person has completed, as owner or buyer."""
    db = _get_db_optional()
    if db is None or not user_id:
        return 0
    return await db["swap_requests"].count_documents(_completed_by(user_id))


async def get_completed_swaps(user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
    """This person's most recent completed swaps, newest first."""
    db = _get_db_optional()
    if db is None or not user_id:
        return []
    swaps = await db["swap_requests"].find(_completed_by(user_id)).to_list(length=None)
    swaps.sort(key=_completed_order, reverse=True)
    return [_convert_id(s) for s in swaps[:limit]]


def _id_filter(request_id: str) -> Dict[str, Any]:
    """Match a swap request by Mongo ObjectId, or by a plain string id."""
    try:
        return {"_id": ObjectId(request_id)}
    except Exception:
        return {"id": request_id}


async def create_swap_request(
    item_id: str,
    requester_id: str,
    credits_required: float,
    owner_id: Optional[str] = None,
    request_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a new swap request. request_id, if given, becomes its id (so the
    item can be reserved for the request before it is written)."""
    db = get_db()
    swap_requests_collection = db["swap_requests"]

    request = {
        "item_id": item_id,
        "requester_id": requester_id,
        # Stored so the swap still knows its owner if the item is later deleted.
        "owner_id": owner_id,
        "credits_required": credits_required,
        # pending, approved, completed, rejected, cancelled
        "status": "pending",
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
    }

    if request_id:
        request["_id"] = ObjectId(request_id)
    result = await swap_requests_collection.insert_one(request)
    request["_id"] = result.inserted_id
    return _convert_id(request)


async def get_swap_request(request_id: str) -> Optional[Dict[str, Any]]:
    """Get a swap request by ID."""
    db = get_db()
    swap_requests_collection = db["swap_requests"]
    try:
        request = await swap_requests_collection.find_one({"_id": ObjectId(request_id)})
    except Exception:
        # If ObjectId conversion fails, try with string id
        request = await swap_requests_collection.find_one({"id": request_id})
    return _convert_id(request)


async def get_pending_requests_for_item(item_id: str) -> List[Dict[str, Any]]:
    """Get all pending swap requests for an item."""
    db = get_db()
    swap_requests_collection = db["swap_requests"]
    cursor = swap_requests_collection.find({"item_id": item_id, "status": "pending"})
    requests = await cursor.to_list(length=None)
    return [_convert_id(req) for req in requests]


async def get_pending_requests_for_owner(owner_id: str) -> List[Dict[str, Any]]:
    """Get all pending swap requests for items owned by a user."""
    from services.storage_service import get_item

    db = get_db()
    swap_requests_collection = db["swap_requests"]
    cursor = swap_requests_collection.find({"status": "pending"})
    all_pending = await cursor.to_list(length=None)

    owner_requests = []
    for req in all_pending:
        item = await get_item(req.get("item_id"))
        if item and item.get("owner_id") == owner_id:
            owner_requests.append(_convert_id(req))

    return owner_requests


async def get_requests_for_requester(requester_id: str) -> List[Dict[str, Any]]:
    """Get all swap requests made by a user (includes all statuses)."""
    db = _get_db_optional()
    if db is None:
        return []

    swap_requests_collection = db["swap_requests"]
    cursor = swap_requests_collection.find({"requester_id": requester_id})
    requests = await cursor.to_list(length=None)
    return [_convert_id(req) for req in requests]


async def get_pending_requests_count_for_user(requester_id: str) -> int:
    """Count pending requests for a user (test-friendly helper)."""
    db = _get_db_optional()
    if db is None:
        return 0

    swap_requests_collection = db["swap_requests"]
    try:
        return await swap_requests_collection.count_documents(
            {"requester_id": requester_id, "status": "pending"}
        )
    except Exception:
        # Fallback if count_documents unavailable (e.g., mocked collections)
        cursor = swap_requests_collection.find(
            {"requester_id": requester_id, "status": "pending"}
        )
        requests = await cursor.to_list(length=None)
        return len(requests)


async def get_monthly_requests_count_for_user(requester_id: str) -> int:
    """Count swap requests created by a user this calendar month.

    Used to enforce per-tier monthly swap request caps. Counts every
    request (pending, approved, rejected, cancelled) initiated by the
    user during the current calendar month.
    """
    db = _get_db_optional()
    if db is None:
        return 0

    now = datetime.now()
    month_start = datetime(now.year, now.month, 1).isoformat()

    swap_requests_collection = db["swap_requests"]
    query = {
        "requester_id": requester_id,
        "created_at": {"$gte": month_start},
    }
    try:
        return await swap_requests_collection.count_documents(query)
    except Exception:
        cursor = swap_requests_collection.find(query)
        requests = await cursor.to_list(length=None)
        return len(requests)


async def get_requests_for_owner(
    owner_id: str, statuses: tuple = ACTIVE_SWAP_STATUSES
) -> List[Dict[str, Any]]:
    """Get swap requests in the given statuses for items owned by a user."""
    from services.storage_service import get_item

    db = get_db()
    swap_requests_collection = db["swap_requests"]
    cursor = swap_requests_collection.find({"status": {"$in": list(statuses)}})
    candidates = await cursor.to_list(length=None)

    owner_requests = []
    for req in candidates:
        req_owner_id = req.get("owner_id")
        if not req_owner_id:
            item = await get_item(req.get("item_id"))
            req_owner_id = item.get("owner_id") if item else None
        if req_owner_id == owner_id:
            owner_requests.append(_convert_id(req))

    return owner_requests


async def get_active_requests_for_item(item_id: str) -> List[Dict[str, Any]]:
    """Get requests on an item that are still in progress (pending or approved)."""
    db = _get_db_optional()
    if db is None:
        return []
    cursor = db["swap_requests"].find(
        {"item_id": item_id, "status": {"$in": list(ACTIVE_SWAP_STATUSES)}}
    )
    requests = await cursor.to_list(length=None)
    return [_convert_id(req) for req in requests]


async def get_held_credits(user_id: str) -> float:
    """Sum of credits_required across the user's pending and approved requests.

    These credits have left the user's balance but have not been paid to anyone
    yet, so they are shown as "on hold".
    """
    db = _get_db_optional()
    if db is None:
        return 0.0
    cursor = db["swap_requests"].find(
        {
            "requester_id": user_id,
            "$or": [
                {"status": {"$in": list(ACTIVE_SWAP_STATUSES)}},
                # Declined at pickup, but the refund has not gone through yet
                {
                    "status": "declined_at_pickup",
                    "decline_settled": False,
                    "refunded_at": {"$exists": False},
                },
                # Expired, but the refund has not gone through yet
                {
                    "status": "expired",
                    "expiry_settled": False,
                    "refunded_at": {"$exists": False},
                },
            ],
        }
    )
    requests = await cursor.to_list(length=None)
    return float(sum(req.get("credits_required", 0) or 0 for req in requests))


async def get_ended_swaps_for_user(user_id: str) -> List[Dict[str, Any]]:
    """Get swaps that have ended (see ENDED_SWAP_STATUSES) where the user is
    either the owner or the requester."""
    from services.storage_service import get_item

    db = get_db()
    swap_requests_collection = db["swap_requests"]
    cursor = swap_requests_collection.find(
        {"status": {"$in": list(ENDED_SWAP_STATUSES)}}
    )
    ended = await cursor.to_list(length=None)

    swaps = []
    for req in ended:
        item_owner_id = req.get("owner_id")
        if not item_owner_id:
            item = await get_item(req.get("item_id"))
            item_owner_id = item.get("owner_id") if item else None
        if item_owner_id == user_id or req.get("requester_id") == user_id:
            swaps.append(_convert_id(req))

    return swaps


async def transition_swap_request(
    request_id: str,
    from_status: str,
    to_status: str,
    extra_fields: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Move a request from one status to another, but only if it is still in
    from_status.

    This is a single guarded update, so two calls racing on the same request
    (for example Got it twice) can never both succeed. Returns the updated
    request, or None if the request was not in from_status any more.
    """
    db = get_db()
    swap_requests_collection = db["swap_requests"]

    id_filter = _id_filter(request_id)
    update_data = {
        "status": to_status,
        "updated_at": datetime.now().isoformat(),
        **(extra_fields or {}),
    }
    result = await swap_requests_collection.update_one(
        {**id_filter, "status": from_status}, {"$set": update_data}
    )
    if result.modified_count == 0:
        return None
    request = await swap_requests_collection.find_one(id_filter)
    return _convert_id(request)


async def update_swap_request_where(
    request_id: str,
    conditions: Dict[str, Any],
    set_fields: Optional[Dict[str, Any]] = None,
    unset_fields: Optional[List[str]] = None,
) -> Optional[Dict[str, Any]]:
    """Update a request only if it still matches conditions (one guarded write).

    Returns the updated request, or None if it no longer matched.
    """
    db = get_db()
    swap_requests_collection = db["swap_requests"]

    id_filter = _id_filter(request_id)
    update: Dict[str, Any] = {
        "$set": {"updated_at": datetime.now().isoformat(), **(set_fields or {})}
    }
    if unset_fields:
        update["$unset"] = {field: "" for field in unset_fields}
    result = await swap_requests_collection.update_one(
        {**id_filter, **conditions}, update
    )
    if result.modified_count == 0:
        return None
    request = await swap_requests_collection.find_one(id_filter)
    return _convert_id(request)


async def update_swap_request(request_id: str, status: str) -> Optional[Dict[str, Any]]:
    """Update swap request status (approved, rejected, cancelled)."""
    db = get_db()
    swap_requests_collection = db["swap_requests"]

    update_data = {"status": status, "updated_at": datetime.now().isoformat()}

    try:
        result = await swap_requests_collection.update_one(
            {"_id": ObjectId(request_id)}, {"$set": update_data}
        )
        if result.matched_count == 0:
            return None
        # Fetch updated request
        request = await swap_requests_collection.find_one({"_id": ObjectId(request_id)})
        return _convert_id(request)
    except Exception:
        # If ObjectId conversion fails, try with string id
        result = await swap_requests_collection.update_one(
            {"id": request_id}, {"$set": update_data}
        )
        if result.matched_count == 0:
            return None
        request = await swap_requests_collection.find_one({"id": request_id})
        return _convert_id(request)


async def cancel_swap_request(request_id: str) -> Optional[Dict[str, Any]]:
    """Cancel a swap request by updating its status to 'cancelled'.

    This is a convenience function that calls update_swap_request with 'cancelled' status.
    """
    return await update_swap_request(request_id, "cancelled")


async def cancel_other_pending_requests(item_id: str, exclude_request_id: str = None):
    """Cancel all other pending requests for an item (when one is approved).

    This is used when a swap request is approved to automatically cancel any other
    pending requests for the same item.
    """
    db = get_db()
    swap_requests_collection = db["swap_requests"]

    query = {"item_id": item_id, "status": "pending"}
    if exclude_request_id:
        try:
            query["_id"] = {"$ne": ObjectId(exclude_request_id)}
        except Exception:
            query["id"] = {"$ne": exclude_request_id}

    update_data = {"status": "cancelled", "updated_at": datetime.now().isoformat()}

    await swap_requests_collection.update_many(query, {"$set": update_data})
