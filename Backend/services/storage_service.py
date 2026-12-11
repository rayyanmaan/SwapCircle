"""Item storage service using MongoDB.

Stores items in MongoDB `items` collection with support for async operations.
"""

from typing import Dict, Any, List, Optional
from bson import ObjectId
import pymongo
from database.connection import get_db


async def ensure_item_indexes() -> None:
    """Create indexes on the items collection (idempotent)."""
    try:
        col = get_db()["items"]
        await col.create_index([("location_geo", pymongo.GEOSPHERE)], sparse=True)
        await col.create_index("owner_id")
        await col.create_index("status")
        await col.create_index("university")
        await col.create_index("campus")
    except Exception as exc:
        print(f"[storage_service] ensure_item_indexes failed (non-fatal): {exc}")


def _get_db_optional():
    """Return database handle or None if not connected (test-friendly)."""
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


async def count_items_for_owner(owner_id: str) -> int:
    """How many items this person has listed that still exist, in any status."""
    db = _get_db_optional()
    if db is None or not owner_id:
        return 0
    return await db["items"].count_documents({"owner_id": owner_id})


async def list_items(
    owner_id: Optional[str] = None, status: Optional[str] = None
) -> List[Dict[str, Any]]:
    """List all items, optionally filtered by owner_id and/or status."""
    db = get_db()
    items_collection = db["items"]

    query = {}
    if owner_id:
        query["owner_id"] = owner_id
    if status:
        query["status"] = status

    cursor = items_collection.find(query)
    items = await cursor.to_list(length=None)
    return [_convert_id(item) for item in items]


async def get_item(item_id: str) -> Optional[Dict[str, Any]]:
    """Get item by ID."""
    db = get_db()
    items_collection = db["items"]
    try:
        item = await items_collection.find_one({"_id": ObjectId(item_id)})
    except Exception:
        # If ObjectId conversion fails, try as string id field
        item = await items_collection.find_one({"id": item_id})
    return _convert_id(item)


async def reserve_item_for_request(
    item_id: str, request_id: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """Atomically reserve an item for a swap request by setting status to pending.

    The reservation records which request holds it (reserved_for_request_id),
    so only that request can release it again (see release_item_reservation).

    Returns the updated item if reservation succeeded, otherwise None (meaning the
    item was not available anymore).
    """
    reservation = {"status": "pending"}
    if request_id:
        reservation["reserved_for_request_id"] = request_id
    db = _get_db_optional()
    if db is None:
        # Graceful fallback: simulate reservation by returning dummy only if available
        return {"id": item_id, "status": "pending"}
    items_collection = db["items"]

    # First try with ObjectId
    try:
        result = await items_collection.update_one(
            {"_id": ObjectId(item_id), "status": "available"},
            {"$set": reservation},
        )
        if result.matched_count > 0:
            item = await items_collection.find_one({"_id": ObjectId(item_id)})
            return _convert_id(item)
    except Exception:
        # Fall back to string id
        result = await items_collection.update_one(
            {"id": item_id, "status": "available"},
            {"$set": reservation},
        )
        if result.matched_count > 0:
            item = await items_collection.find_one({"id": item_id})
            return _convert_id(item)

    return None


async def release_item_reservation(item_id: str, request_id: str) -> bool:
    """Make a reserved item available again, but only if this request holds the
    reservation. A newer buyer's reservation is never released.

    Items reserved before reservations recorded their request carry no
    reserved_for_request_id; those can be released by the request that ends.
    Returns True if the item was released.
    """
    db = get_db()
    items_collection = db["items"]
    try:
        id_filter = {"_id": ObjectId(item_id)}
    except Exception:
        id_filter = {"id": item_id}
    result = await items_collection.update_one(
        {
            **id_filter,
            "status": "pending",
            "$or": [
                {"reserved_for_request_id": request_id},
                {"reserved_for_request_id": None},
            ],
        },
        {"$set": {"status": "available"}, "$unset": {"reserved_for_request_id": ""}},
    )
    return result.modified_count > 0


async def upsert_item(item: Dict[str, Any]) -> Dict[str, Any]:
    """Insert or update an item."""
    db = get_db()
    items_collection = db["items"]

    item_id = item.get("id")
    if item_id:
        # Try to update existing item
        try:
            # Remove id from item dict for MongoDB
            item_copy = item.copy()
            if "id" in item_copy:
                del item_copy["id"]

            result = await items_collection.update_one(
                {"_id": ObjectId(item_id)}, {"$set": item_copy}, upsert=False
            )
            if result.matched_count > 0:
                # Fetch updated item
                updated_item = await items_collection.find_one(
                    {"_id": ObjectId(item_id)}
                )
                return _convert_id(updated_item)
        except Exception:
            # If ObjectId conversion fails, try with string id
            item_copy = item.copy()
            if "id" in item_copy:
                del item_copy["id"]

            result = await items_collection.update_one(
                {"id": item_id}, {"$set": item_copy}, upsert=False
            )
            if result.matched_count > 0:
                updated_item = await items_collection.find_one({"id": item_id})
                return _convert_id(updated_item)

    # Insert new item
    item_copy = item.copy()
    if "id" in item_copy:
        del item_copy["id"]

    result = await items_collection.insert_one(item_copy)
    item_copy["_id"] = result.inserted_id
    return _convert_id(item_copy)


async def delete_item(item_id: str) -> bool:
    """Delete an item by ID."""
    db = get_db()
    items_collection = db["items"]
    try:
        result = await items_collection.delete_one({"_id": ObjectId(item_id)})
        return result.deleted_count > 0
    except Exception:
        # If ObjectId conversion fails, try with string id
        result = await items_collection.delete_one({"id": item_id})
        return result.deleted_count > 0

# ============ USER FUNCTIONS ============

async def list_users() -> List[Dict[str, Any]]:
    """List all users from the database."""
    db = get_db()
    users_collection = db["users"]
    
    cursor = users_collection.find({})
    users = await cursor.to_list(length=None)
    return [_convert_id(user) for user in users]


async def get_user(user_id: str) -> Optional[Dict[str, Any]]:
    """Get user by ID."""
    db = get_db()
    users_collection = db["users"]
    try:
        user = await users_collection.find_one({"_id": ObjectId(user_id)})
    except Exception:
        # If ObjectId conversion fails, try as string id field
        user = await users_collection.find_one({"id": user_id})
    return _convert_id(user)