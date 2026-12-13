"""Swap request models for managing swap requests between users."""

from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Optional
from enum import Enum
from datetime import datetime


class SwapRequestStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    DECLINED_AT_PICKUP = "declined_at_pickup"
    EXPIRED = "expired"


# Requests whose credits are still held from the buyer (counted as "on hold").
ACTIVE_SWAP_STATUSES = (SwapRequestStatus.PENDING.value, SwapRequestStatus.APPROVED.value)

# Requests that have ended and belong in swap history.
ENDED_SWAP_STATUSES = (
    SwapRequestStatus.COMPLETED.value,
    SwapRequestStatus.DECLINED_AT_PICKUP.value,
    SwapRequestStatus.EXPIRED.value,
)


class DeclineReason(str, Enum):
    """Why the buyer turned the item down at pickup."""

    DAMAGED = "damaged"
    WRONG_SIZE = "wrong_size"
    NOT_AS_PICTURED = "not_as_pictured"
    OTHER = "other"


DECLINE_NOTE_MAX_LENGTH = 300


class DeclineAtPickupRequest(BaseModel):
    reason: DeclineReason
    note: Optional[str] = Field(default=None, max_length=DECLINE_NOTE_MAX_LENGTH)

    @field_validator("note", mode="before")
    @classmethod
    def _strip_note(cls, value):
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @model_validator(mode="after")
    def _note_required_for_other(self):
        if self.reason == DeclineReason.OTHER and not self.note:
            raise ValueError("A note is required when the reason is other")
        return self


class SwapRequestCreate(BaseModel):
    item_id: str
    requester_id: str
    credits_required: float


class SwapRequestOut(BaseModel):
    id: str
    item_id: str
    requester_id: str
    credits_required: float
    status: SwapRequestStatus
    created_at: str
    updated_at: Optional[str] = None
    approved_at: Optional[str] = None
    completed_at: Optional[str] = None
    declined_at: Optional[str] = None
    decline_reason: Optional[DeclineReason] = None
    decline_note: Optional[str] = None
    pickup_by: Optional[str] = None
    expired_at: Optional[str] = None
    overdue_notified_at: Optional[str] = None


class SwapRequestUpdate(BaseModel):
    status: SwapRequestStatus

