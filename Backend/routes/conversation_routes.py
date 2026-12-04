"""Item chat routes.

- GET  /conversations                       my conversations, newest first
- POST /conversations         { item_id }   open or reuse; 403 on your own item
- GET  /conversations/unread-count          how many conversations have unread messages
- GET  /conversations/{id}                  one conversation with its item and the other person
- GET  /conversations/{id}/messages?after=  messages, optionally only newer than a time
- POST /conversations/{id}/messages { body } send a text message
- POST /conversations/{id}/read             mark read for me

Only the conversation's owner and buyer can read or write it; anyone else gets
404, so the API doesn't confirm the conversation exists.
"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, field_validator

from services import auth_service, conversation_service, storage_service
from services.conversation_service import MESSAGE_MAX_LENGTH
from services.user_service import get_user_by_id

router = APIRouter(prefix="/conversations", tags=["conversations"])

NOT_FOUND = "conversation not found"


class OpenConversationRequest(BaseModel):
    item_id: str = Field(min_length=1)


class SendMessageRequest(BaseModel):
    body: str = Field(min_length=1, max_length=MESSAGE_MAX_LENGTH)

    @field_validator("body", mode="before")
    @classmethod
    def _strip(cls, value):
        return value.strip() if isinstance(value, str) else value


def _public_user(user: Optional[dict]) -> Optional[dict]:
    if not user:
        return None
    return {
        "id": user.get("id"),
        "username": user.get("username") or "Unknown",
        "full_name": user.get("full_name"),
        "profile_pic": user.get("profile_pic"),
    }


def _item_summary(item: Optional[dict]) -> Optional[dict]:
    """What a chat shows about the item; None once the item has been deleted."""
    if not item:
        return None
    images = item.get("images") or []
    return {
        "id": item.get("id"),
        "title": item.get("title"),
        "status": item.get("status"),
        "credits": item.get("credits"),
        "image": images[0] if images else None,
    }


async def _present(conversation: Dict[str, Any], user_id: str) -> Dict[str, Any]:
    """The conversation as the signed-in user sees it."""
    try:
        item = await storage_service.get_item(conversation.get("item_id"))
    except Exception:
        item = None
    other_id = conversation_service.other_member_id(conversation, user_id)
    other = await get_user_by_id(other_id) if other_id else None
    return {
        "id": conversation["id"],
        "item_id": conversation.get("item_id"),
        "item": _item_summary(item),
        "owner_id": conversation.get("owner_id"),
        "buyer_id": conversation.get("buyer_id"),
        "role": "owner" if conversation.get("owner_id") == user_id else "buyer",
        "other_user": _public_user(other) or {"id": other_id, "username": "Unknown"},
        "created_at": conversation.get("created_at"),
        "last_message_at": conversation.get("last_message_at"),
        "last_message_preview": conversation.get("last_message_preview") or "",
        "unread_count": int((conversation.get("unread") or {}).get(user_id, 0) or 0),
    }


async def _member_conversation_or_404(conversation_id: str, user_id: str) -> Dict[str, Any]:
    conversation = await conversation_service.get_conversation_for_member(
        conversation_id, user_id
    )
    if not conversation:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return conversation


@router.get("", status_code=status.HTTP_200_OK)
async def list_conversations(request: Request):
    user_id = auth_service.get_user_id_from_request(request)
    conversations = await conversation_service.list_conversations(user_id)
    return [await _present(c, user_id) for c in conversations]


@router.post("", status_code=status.HTTP_200_OK)
async def open_conversation(body: OpenConversationRequest, request: Request):
    """Open the signed-in buyer's conversation about an item, or reuse it."""
    user_id = auth_service.get_user_id_from_request(request)

    item = await storage_service.get_item(body.item_id)
    if not item:
        raise HTTPException(status_code=404, detail="item not found")

    owner_id = item.get("owner_id")
    if not owner_id:
        raise HTTPException(status_code=400, detail="This item has no owner to message")
    if owner_id == user_id:
        raise HTTPException(
            status_code=403, detail="You can't start a conversation about your own item"
        )

    conversation = await conversation_service.open_conversation(
        item_id=item.get("id") or body.item_id, owner_id=owner_id, buyer_id=user_id
    )
    return await _present(conversation, user_id)


@router.get("/unread-count", status_code=status.HTTP_200_OK)
async def unread_count(request: Request):
    user_id = auth_service.get_user_id_from_request(request)
    count = await conversation_service.count_unread_conversations(user_id)
    return {"count": count}


@router.get("/{conversation_id}", status_code=status.HTTP_200_OK)
async def get_conversation(conversation_id: str, request: Request):
    user_id = auth_service.get_user_id_from_request(request)
    conversation = await _member_conversation_or_404(conversation_id, user_id)
    return await _present(conversation, user_id)


@router.get("/{conversation_id}/messages", status_code=status.HTTP_200_OK)
async def get_messages(
    conversation_id: str,
    request: Request,
    after: Optional[str] = Query(default=None),
):
    user_id = auth_service.get_user_id_from_request(request)
    conversation = await _member_conversation_or_404(conversation_id, user_id)
    return await conversation_service.list_messages(conversation["id"], after=after)


@router.post("/{conversation_id}/messages", status_code=status.HTTP_201_CREATED)
async def send_message(conversation_id: str, body: SendMessageRequest, request: Request):
    user_id = auth_service.get_user_id_from_request(request)
    conversation = await _member_conversation_or_404(conversation_id, user_id)
    return await conversation_service.send_message(conversation, user_id, body.body)


@router.post("/{conversation_id}/read", status_code=status.HTTP_200_OK)
async def mark_read(conversation_id: str, request: Request):
    user_id = auth_service.get_user_id_from_request(request)
    conversation = await _member_conversation_or_404(conversation_id, user_id)
    await conversation_service.mark_read(conversation, user_id)
    return {"status": "ok", "unread_count": 0}
