"""Reviews left after a completed swap.

The ratings collection also holds the old pair ratings (no swap_request_id).
They stay in the database but no read counts or shows them.
"""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, StrictInt, field_validator

REVIEW_TEXT_MAX = 300


class ReviewCreate(BaseModel):
    """POST /ratings: one review of the other person on a completed swap."""

    swap_request_id: str = Field(..., min_length=1)
    # A whole number only: no true/false, "4" or 4.0.
    stars: StrictInt = Field(..., ge=1, le=5, description="Rating from 1 to 5 stars")
    text: Optional[str] = Field(None, max_length=REVIEW_TEXT_MAX)

    @field_validator("text", mode="before")
    @classmethod
    def _strip_text(cls, value):
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("text must be a string")
        value = value.strip()
        return value or None


class ReviewOut(BaseModel):
    id: str
    swap_request_id: str
    rater_user_id: str
    rated_user_id: str
    stars: int = Field(..., ge=1, le=5)
    text: Optional[str] = None
    item_id: Optional[str] = None
    item_title: Optional[str] = None
    created_at: datetime


class ReviewerOut(BaseModel):
    id: str
    username: Optional[str] = None
    full_name: Optional[str] = None
    profile_pic: Optional[str] = None


class ProfileReviewOut(BaseModel):
    """A review as a profile shows it."""

    id: str
    stars: int
    text: Optional[str] = None
    item_title: Optional[str] = None
    created_at: datetime
    reviewer: Optional[ReviewerOut] = None


class MyReviewOut(BaseModel):
    reviewed: bool
    review: Optional[ReviewOut] = None


class UserRatingStats(BaseModel):
    """Model for user rating statistics."""
    average_rating: float = Field(..., ge=0.0, le=5.0)
    total_ratings: int = Field(..., ge=0)
    rating_breakdown: Optional[dict] = None  # Optional: {1: count, 2: count, ...}
