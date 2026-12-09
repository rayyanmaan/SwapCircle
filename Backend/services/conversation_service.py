"""Item chat: conversations between a buyer and an item's owner, and their messages.

One conversation per (item, buyer). Only the buyer starts one; the owner
replies inside it.

Messages are the source of truth. Each conversation also keeps, for the inbox:
the last message's time and a short preview, a per-person `read_at` (read up
to this time) and a per-person `unread` count. These inbox fields are always
recomputed from the stored messages (never incremented), so recomputing them
again after a failure or a retry gives the same answer.

Messages are plain text for now. The `type` field leaves room for other kinds
of message later (for example "pickup_proposal").
"""

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import pymongo
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from database.connection import get_db

MESSAGE_TYPE_TEXT = "text"
MESSAGE_TYPE_PICKUP_PROPOSAL = "pickup_proposal"

RETRY_KEY_CONFLICT = "That message id was already used. Please try again."


class RetryKeyConflict(Exception):
    """A client_message_id that already belongs to a different message: another
    sender's, or another kind (a text message's key reused for a pickup)."""


def check_retry_key(message: Dict[str, Any], sender_id: str, message_type: str) -> None:
    """Raise RetryKeyConflict unless message is the same sender's same kind."""
    if message.get("sender_id") != sender_id or (
        message.get("type") or MESSAGE_TYPE_TEXT
    ) != message_type:
        raise RetryKeyConflict()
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
        # A retried send carries the same client_message_id and can't be stored twice
        await db["messages"].create_index(
            [("conversation_id", pymongo.ASCENDING), ("client_message_id", pymongo.ASCENDING)],
            unique=True,
            partialFilterExpression={"client_message_id": {"$exists": True}},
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
                    "read_at": {},
                    "last_emailed_at": {},
                }
            },
            upsert=True,
            return_document=pymongo.ReturnDocument.AFTER,
        )
    except DuplicateKeyError:
        # Two taps at once: the other one created it
        doc = await col.find_one(query)
    return _convert_id(doc)


async def find_conversation(item_id: str, buyer_id: str) -> Optional[Dict[str, Any]]:
    """The buyer's conversation about this item, or None. Never creates one."""
    doc = await get_db()["conversations"].find_one({"item_id": item_id, "buyer_id": buyer_id})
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
    col = get_db()["messages"]
    query: Dict[str, Any] = {"conversation_id": conversation_id}
    if after:
        query["created_at"] = {"$gt": after}
        cursor = col.find(query).sort("created_at", pymongo.ASCENDING).limit(limit)
        docs = await cursor.to_list(length=limit)
    else:
        # The newest `limit` messages, fetched newest first, shown oldest first
        cursor = col.find(query).sort("created_at", pymongo.DESCENDING).limit(limit)
        docs = await cursor.to_list(length=limit)
        docs.reverse()
    return [_convert_id(d) for d in docs]


async def _count_unread(conversation_id: str, user_id: str, read_at: Optional[str]) -> int:
    """Messages from the other person that are newer than user_id's read_at."""
    query: Dict[str, Any] = {"conversation_id": conversation_id, "sender_id": {"$ne": user_id}}
    if read_at:
        query["created_at"] = {"$gt": read_at}
    return await get_db()["messages"].count_documents(query)


async def sync_conversation(conversation_id: str) -> Optional[Dict[str, Any]]:
    """Recompute the inbox fields from the stored messages.

    Safe to repeat: it sets values from the messages rather than adding to
    them, so running it again (after a failure, or on a retry) can't double
    anything.
    """
    db = get_db()
    oid = _oid(conversation_id)
    conversation = await db["conversations"].find_one({"_id": oid}) if oid else None
    if not conversation:
        return None

    newest = await (
        db["messages"]
        .find({"conversation_id": conversation_id})
        .sort("created_at", pymongo.DESCENDING)
        .limit(1)
        .to_list(length=1)
    )
    read_at = conversation.get("read_at") or {}
    fields: Dict[str, Any] = {}
    if newest:
        fields["last_message_at"] = newest[0]["created_at"]
        fields["last_message_preview"] = newest[0]["body"][:PREVIEW_LENGTH]
    for member in (conversation.get("owner_id"), conversation.get("buyer_id")):
        if member:
            fields[f"unread.{member}"] = await _count_unread(
                conversation_id, member, read_at.get(member)
            )
    await db["conversations"].update_one({"_id": oid}, {"$set": fields})
    return _convert_id(await db["conversations"].find_one({"_id": oid}))


async def find_message(conversation_id: str, message_id: str) -> Optional[Dict[str, Any]]:
    """A message in this conversation, by id."""
    oid = _oid(message_id)
    if oid is None:
        return None
    message = await get_db()["messages"].find_one(
        {"_id": oid, "conversation_id": conversation_id}
    )
    return _convert_id(message)


async def find_by_client_message_id(
    conversation_id: str, client_message_id: str
) -> Optional[Dict[str, Any]]:
    message = await get_db()["messages"].find_one(
        {"conversation_id": conversation_id, "client_message_id": client_message_id}
    )
    return _convert_id(message)


async def update_message_where(
    conversation_id: str, message_id: str, conditions: Dict[str, Any], set_fields: Dict[str, Any]
) -> bool:
    """Change a message only if it still matches conditions (one guarded write)."""
    oid = _oid(message_id)
    if oid is None:
        return False
    result = await get_db()["messages"].update_one(
        {"_id": oid, "conversation_id": conversation_id, **conditions}, {"$set": set_fields}
    )
    return result.modified_count > 0


async def send_message(
    conversation: Dict[str, Any],
    sender_id: str,
    body: str,
    client_message_id: Optional[str] = None,
    message_type: str = None,
    extra_fields: Optional[Dict[str, Any]] = None,
    message_id: Optional[str] = None,
) -> Tuple[Dict[str, Any], bool]:
    """Store a message, then bring the inbox fields up to date.

    Text by default; other kinds (a pickup suggestion) pass message_type and
    their own fields, and still count for the preview and unread counts.
    message_id, if given, becomes the message's id.

    Returns (message, created): created is False when this was a retry of a
    message that was already stored. Raises RetryKeyConflict if the
    client_message_id belongs to another sender's message or another kind.

    With a client_message_id, sending the same message again (a retry after an
    error) returns the stored message instead of storing it twice, and still
    finishes the inbox update. If the inbox update fails, the message is
    already stored: retrying, or the next fetch of the conversation, fixes it.
    """
    col = get_db()["messages"]
    message: Optional[Dict[str, Any]] = None
    created = False
    if client_message_id:
        message = await col.find_one(
            {"conversation_id": conversation["id"], "client_message_id": client_message_id}
        )

    if message is None:
        message = {
            "conversation_id": conversation["id"],
            "sender_id": sender_id,
            "type": message_type or MESSAGE_TYPE_TEXT,
            "body": body,
            "created_at": _now(),
            **(extra_fields or {}),
        }
        if message_id:
            message["_id"] = _oid(message_id)
        if client_message_id:
            message["client_message_id"] = client_message_id
        try:
            result = await col.insert_one(message)
            message["_id"] = result.inserted_id
            created = True
        except DuplicateKeyError:
            # The same retry arrived twice at once; the other one stored it
            message = await col.find_one(
                {"conversation_id": conversation["id"], "client_message_id": client_message_id}
            )
    if not created:
        check_retry_key(message, sender_id, message_type or MESSAGE_TYPE_TEXT)

    await sync_conversation(conversation["id"])
    return _convert_id(message), created


async def claim_email_slot(
    conversation_id: str, recipient_id: str, now: str, not_since: str
) -> bool:
    """Claim the right to email recipient_id about this conversation.

    Succeeds only if they haven't been emailed about it since `not_since`,
    in one guarded write, so a burst of messages claims it once.
    """
    oid = _oid(conversation_id)
    if oid is None:
        return False
    key = f"last_emailed_at.{recipient_id}"
    result = await get_db()["conversations"].update_one(
        {"_id": oid, "$or": [{key: {"$exists": False}}, {key: {"$lt": not_since}}]},
        {"$set": {key: now}},
    )
    return result.modified_count > 0


async def mark_read(conversation: Dict[str, Any], user_id: str, up_to: str) -> int:
    """Mark the conversation read for user_id up to a message time.

    Only moves forward, so an older acknowledgement can't un-read anything, and
    a message newer than up_to stays unread. Returns the user's unread count.
    """
    db = get_db()
    oid = ObjectId(conversation["id"])
    key = f"read_at.{user_id}"
    await db["conversations"].update_one(
        {"_id": oid, "$or": [{key: {"$exists": False}}, {key: {"$lt": up_to}}]},
        {"$set": {key: up_to}},
    )
    synced = await sync_conversation(conversation["id"])
    return int(((synced or {}).get("unread") or {}).get(user_id, 0) or 0)
