"""Item chat: conversations between a buyer and an item's owner, and their messages.

One conversation per (item, buyer). Only the buyer starts one; the owner
replies inside it. Each conversation keeps the last message's time and a short
preview for the inbox, and a per-person unread counter.

Messages are plain text for now. The `type` field leaves room for other kinds
of message later (for example "pickup_proposal").
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

import pymongo
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from database.connection import get_db

MESSAGE_TYPE_TEXT = "text"
MESSAGE_MAX_LENGTH = 1000
PREVIEW_LENGTH = 80


def _now() -> str:
    # Fixed width, so stored times compare correctly as strings (used by ?after=)
    return datetime.now().isoformat(timespec="microseconds")


def _oid(value: str) -> Optional[ObjectId]:
    try:
        return ObjectId(value)
    except Exception:
        return None


def _convert_id(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if doc is None:
        return None
    doc = dict(doc)
    if "_id" in doc:
        doc["id"] = str(doc.pop("_id"))
    return doc


def _member_filter(user_id: str) -> Dict[str, Any]:
    return {"$or": [{"owner_id": user_id}, {"buyer_id": user_id}]}


async def ensure_conversation_indexes() -> None:
    """Create the chat indexes (idempotent, non-fatal)."""
    try:
        db = get_db()
        await db["conversations"].create_index(
            [("item_id", pymongo.ASCENDING), ("buyer_id", pymongo.ASCENDING)],
            unique=True,
        )
        await db["conversations"].create_index("owner_id")
        await db["conversations"].create_index("buyer_id")
        await db["messages"].create_index(
            [("conversation_id", pymongo.ASCENDING), ("created_at", pymongo.ASCENDING)]
        )
    except Exception as exc:
        print(f"[conversation_service] ensure_conversation_indexes failed (non-fatal): {exc}")


def other_member_id(conversation: Dict[str, Any], user_id: str) -> str:
    """The person in the conversation who isn't user_id."""
    if conversation.get("owner_id") == user_id:
        return conversation.get("buyer_id")
    return conversation.get("owner_id")


async def open_conversation(item_id: str, owner_id: str, buyer_id: str) -> Dict[str, Any]:
    """Return the buyer's conversation about this item, creating it if needed."""
    col = get_db()["conversations"]
    query = {"item_id": item_id, "buyer_id": buyer_id}
    try:
        doc = await col.find_one_and_update(
            query,
            {
                "$setOnInsert": {
                    "owner_id": owner_id,
                    "created_at": _now(),
                    "last_message_at": None,
                    "last_message_preview": "",
                    "unread": {},
                }
            },
            upsert=True,
            return_document=pymongo.ReturnDocument.AFTER,
        )
    except DuplicateKeyError:
        # Two taps at once: the other one created it
        doc = await col.find_one(query)
    return _convert_id(doc)


async def get_conversation_for_member(
    conversation_id: str, user_id: str
) -> Optional[Dict[str, Any]]:
    """The conversation if user_id is its owner or buyer, else None."""
    oid = _oid(conversation_id)
    if oid is None:
        return None
    doc = await get_db()["conversations"].find_one(
        {"_id": oid, **_member_filter(user_id)}
    )
    return _convert_id(doc)


async def list_conversations(user_id: str) -> List[Dict[str, Any]]:
    """The user's conversations, newest activity first.

    An owner only sees a conversation once it has a message, so a buyer opening
    a chat without writing anything doesn't show up in the owner's inbox.
    """
    cursor = get_db()["conversations"].find(
        {
            "$or": [
                {"buyer_id": user_id},
                {"owner_id": user_id, "last_message_at": {"$ne": None}},
            ]
        }
    )
    docs = await cursor.to_list(length=None)
    docs.sort(
        key=lambda d: d.get("last_message_at") or d.get("created_at") or "",
        reverse=True,
    )
    return [_convert_id(d) for d in docs]


async def count_unread_conversations(user_id: str) -> int:
    """How many of the user's conversations have messages they haven't read."""
    return await get_db()["conversations"].count_documents(
        {**_member_filter(user_id), f"unread.{user_id}": {"$gt": 0}}
    )


async def list_messages(
    conversation_id: str, after: Optional[str] = None, limit: int = 500
) -> List[Dict[str, Any]]:
    """Messages oldest to newest, optionally only those after a time."""
    query: Dict[str, Any] = {"conversation_id": conversation_id}
    if after:
        query["created_at"] = {"$gt": after}
    cursor = get_db()["messages"].find(query).sort("created_at", pymongo.ASCENDING)
    if not after:
        # Most recent `limit` messages, still oldest first
        docs = await cursor.to_list(length=None)
        docs = docs[-limit:]
    else:
        docs = await cursor.to_list(length=limit)
    return [_convert_id(d) for d in docs]


async def send_message(
    conversation: Dict[str, Any], sender_id: str, body: str
) -> Dict[str, Any]:
    """Store a text message and update the inbox fields and the other person's unread count."""
    db = get_db()
    created_at = _now()
    message = {
        "conversation_id": conversation["id"],
        "sender_id": sender_id,
        "type": MESSAGE_TYPE_TEXT,
        "body": body,
        "created_at": created_at,
    }
    result = await db["messages"].insert_one(message)
    message["_id"] = result.inserted_id

    recipient_id = other_member_id(conversation, sender_id)
    await db["conversations"].update_one(
        {"_id": ObjectId(conversation["id"])},
        {
            "$set": {
                "last_message_at": created_at,
                "last_message_preview": body[:PREVIEW_LENGTH],
                # Sending means you've seen the conversation
                f"unread.{sender_id}": 0,
            },
            "$inc": {f"unread.{recipient_id}": 1},
        },
    )
    return _convert_id(message)


async def mark_read(conversation: Dict[str, Any], user_id: str) -> None:
    await get_db()["conversations"].update_one(
        {"_id": ObjectId(conversation["id"])},
        {"$set": {f"unread.{user_id}": 0}},
    )
