"""Reviews after a swap, stored in the `ratings` collection.

A review comes from a completed swap, by one of its two people, about the
other one, once per person per swap. It can't be edited or deleted.

The collection also holds the old pair ratings (one per pair of people, no
swap_request_id). They are kept but every read here leaves them out.
"""
from datetime import datetime
from typing import Any, Dict, List, Optional

from pymongo.errors import DuplicateKeyError

from database.connection import get_db

COMPLETED = "completed"

# Matches swap reviews only; old pair ratings have no swap_request_id.
SWAP_REVIEWS = {"swap_request_id": {"$exists": True, "$ne": None}}


class ReviewError(Exception):
    """A review that can't be left, with the HTTP status to answer with."""

    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _convert_id(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Convert MongoDB _id to id for API compatibility."""
    if doc is None:
        return None
    if "_id" in doc:
        doc["id"] = str(doc["_id"])
        del doc["_id"]
    return doc


async def ensure_rating_indexes() -> None:
    """One review per person per swap. Partial, so the old pair ratings
    (which have no swap_request_id) never collide with each other."""
    try:
        await get_db()["ratings"].create_index(
            [("swap_request_id", 1), ("rater_user_id", 1)],
            unique=True,
            partialFilterExpression={"swap_request_id": {"$type": "string"}},
        )
        await get_db()["ratings"].create_index([("rated_user_id", 1), ("created_at", -1)])
    except Exception as exc:
        print(f"[rating_service] ensure_rating_indexes failed (non-fatal): {exc}")


def _people(swap: Dict[str, Any], item: Optional[Dict[str, Any]]) -> tuple:
    owner_id = swap.get("owner_id") or (item or {}).get("owner_id")
    return swap.get("requester_id"), owner_id


async def create_review(
    rater_user_id: str, swap_request_id: str, stars: int, text: Optional[str] = None
) -> Dict[str, Any]:
    """Leave a review on a completed swap. Raises ReviewError (404, 403, 400,
    409) when it can't be left."""
    from services import storage_service, swap_service

    swap = await swap_service.get_swap_request(swap_request_id)
    if not swap:
        raise ReviewError(404, "Swap not found")
    item = await storage_service.get_item(swap.get("item_id")) if swap.get("item_id") else None
    buyer_id, owner_id = _people(swap, item)

    if rater_user_id not in (buyer_id, owner_id):
        raise ReviewError(403, "Only the two people in a swap can review it")
    if swap.get("status") != COMPLETED:
        raise ReviewError(400, "You can review a swap once it's completed")
    rated_user_id = owner_id if rater_user_id == buyer_id else buyer_id
    if not rated_user_id or rated_user_id == rater_user_id:
        raise ReviewError(400, "You can't review yourself")

    # The swap's own id, however the caller spelled it, so one swap is
    # always one key for the duplicate check and the unique index.
    swap_request_id = swap.get("id") or swap_request_id
    ratings = get_db()["ratings"]
    if await ratings.find_one({"swap_request_id": swap_request_id, "rater_user_id": rater_user_id}):
        raise ReviewError(409, "You've already reviewed this swap")

    now = datetime.utcnow()
    review = {
        "swap_request_id": swap_request_id,
        "rater_user_id": rater_user_id,
        "rated_user_id": rated_user_id,
        "stars": stars,
        "text": text,
        "item_id": swap.get("item_id"),
        # Kept on the review, so it still reads right if the item is deleted.
        "item_title": (item or {}).get("title"),
        "created_at": now,
        "updated_at": now,
    }
    try:
        result = await ratings.insert_one(review)
    except DuplicateKeyError:
        # The same person reviewing the same swap at the same moment.
        raise ReviewError(409, "You've already reviewed this swap")
    review["_id"] = result.inserted_id
    return _convert_id(review)


async def get_my_review(swap_request_id: str, rater_user_id: str) -> Optional[Dict[str, Any]]:
    review = await get_db()["ratings"].find_one(
        {"swap_request_id": swap_request_id, "rater_user_id": rater_user_id}
    )
    return _convert_id(review)


async def reviewed_swap_ids(rater_user_id: str, swap_request_ids: List[str]) -> set:
    """Which of these swaps this person has already reviewed (one query)."""
    if not swap_request_ids:
        return set()
    cursor = get_db()["ratings"].find(
        {"rater_user_id": rater_user_id, "swap_request_id": {"$in": list(swap_request_ids)}}
    )
    return {r["swap_request_id"] for r in await cursor.to_list(length=None)}


async def get_user_reviews(rated_user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
    """The most recent reviews of a person, newest first, with each
    reviewer's name and photo."""
    from services.user_service import get_user_by_id

    cursor = (
        get_db()["ratings"]
        .find({"rated_user_id": rated_user_id, **SWAP_REVIEWS})
        .sort("created_at", -1)
        .limit(limit)
    )
    reviews = []
    for doc in await cursor.to_list(length=limit):
        review = _convert_id(doc)
        reviewer = await get_user_by_id(review["rater_user_id"])
        review["reviewer"] = (
            {
                "id": reviewer.get("id") or review["rater_user_id"],
                "username": reviewer.get("username"),
                "full_name": reviewer.get("full_name"),
                "profile_pic": reviewer.get("profile_pic"),
            }
            if reviewer
            else None
        )
        reviews.append(review)
    return reviews


async def get_user_rating_stats(rated_user_id: str) -> Dict[str, Any]:
    """Average stars, number of reviews and a breakdown, from swap reviews
    only (old pair ratings aren't counted), in one aggregation."""
    pipeline = [
        {"$match": {"rated_user_id": rated_user_id, **SWAP_REVIEWS}},
        {"$group": {"_id": "$stars", "count": {"$sum": 1}}},
    ]
    cursor = get_db()["ratings"].aggregate(pipeline)
    groups = await cursor.to_list(length=None)

    breakdown = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    for group in groups:
        stars = group.get("_id")
        if isinstance(stars, int) and 1 <= stars <= 5:
            breakdown[stars] = group.get("count", 0)
    total = sum(breakdown.values())
    if total == 0:
        return {"average_rating": 0.0, "total_ratings": 0, "rating_breakdown": breakdown}
    average = sum(stars * count for stars, count in breakdown.items()) / total
    return {
        "average_rating": round(average, 2),
        "total_ratings": total,
        "rating_breakdown": breakdown,
    }
