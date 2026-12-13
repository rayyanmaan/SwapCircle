from datetime import datetime
from pydantic import BaseModel, EmailStr, Field
from typing import Dict, Literal, Optional, List

from config_defaults.credit_config import TIER_SWAPPER


def user_document(
    email: str,
    username: str,
    full_name: str,
    salt: str,
    password_hash: str,
    profile_pic: Optional[str] = None,
    instagram_handle: Optional[str] = None,
    whatsapp_number: Optional[str] = None,
    facebook_url: Optional[str] = None,
    twitter_handle: Optional[str] = None,
    linkedin_url: Optional[str] = None,
    bio: Optional[str] = None,
    location: Optional[str] = None,
    university: Optional[str] = None,
    campus: Optional[str] = None,
    city: Optional[str] = None,
    country: Optional[str] = None,
    campus_lat: Optional[float] = None,
    campus_lng: Optional[float] = None,
    onboarding_complete: bool = False,
):
    """Create a user document matching the JSON storage structure."""
    return {
        "email": email,
        "username": username,
        "full_name": full_name,
        "credits": 0.0,
        "email_verified": False,
        "salt": salt,
        "password_hash": password_hash,
        "profile_pic": profile_pic,
        "instagram_handle": instagram_handle,
        "whatsapp_number": whatsapp_number,
        "facebook_url": facebook_url,
        "twitter_handle": twitter_handle,
        "linkedin_url": linkedin_url,
        "bio": bio,
        "location": location,
        "university": university,
        "campus": campus,
        "city": city,
        "country": country,
        "campus_lat": campus_lat,
        "campus_lng": campus_lng,
        "onboarding_complete": onboarding_complete,
        "favorites": [],
        "membership_tier": TIER_SWAPPER,
        "membership_bonus_last_granted": None,
    }


class UserCreate(BaseModel):
    email: EmailStr
    username: str
    full_name: Optional[str] = ""
    password: str


class UserUpdate(BaseModel):
    username: Optional[str] = None
    full_name: Optional[str] = None
    bio: Optional[str] = None
    profile_pic: Optional[str] = None
    instagram_handle: Optional[str] = None
    whatsapp_number: Optional[str] = None
    facebook_url: Optional[str] = None
    twitter_handle: Optional[str] = None
    linkedin_url: Optional[str] = None
    location: Optional[str] = None
    university: Optional[str] = None
    campus: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    campus_lat: Optional[float] = None
    campus_lng: Optional[float] = None
    onboarding_complete: Optional[bool] = None
    credits: Optional[float] = None
    email_verified: Optional[bool] = None
    membership_tier: Optional[str] = None
    sizes: Optional[Dict[str, Optional[str]]] = None


class UserOut(BaseModel):
    id: str
    # Only returned to the user themselves.
    email: Optional[EmailStr] = None
    username: str
    full_name: Optional[str] = ""
    bio: Optional[str] = None
    location: Optional[str] = None
    university: Optional[str] = None
    campus: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    campus_lat: Optional[float] = None
    campus_lng: Optional[float] = None
    onboarding_complete: bool = False
    credits: float = 0.0
    email_verified: bool = False
    profile_pic: Optional[str] = None
    instagram_handle: Optional[str] = None
    whatsapp_number: Optional[str] = None
    facebook_url: Optional[str] = None
    twitter_handle: Optional[str] = None
    linkedin_url: Optional[str] = None
    favorites: List[str] = Field(default_factory=list)  # List of item IDs
    average_rating: Optional[float] = None
    total_ratings: int = 0
    # Swaps this person completed, as owner or buyer.
    completed_swaps: int = 0
    # When the account was created (as stored), or None for older accounts.
    joined_at: Optional[str] = None
    # Items this person has listed that still exist, including swapped ones.
    items_listed: int = 0
    membership_tier: str = TIER_SWAPPER
    # Saved sizes for the My sizes filter; only returned to the user themselves.
    sizes: Optional[Dict[str, Optional[str]]] = None


class ProfileSwapOut(BaseModel):
    """A completed swap as a profile shows it. Says nothing about the other
    person in the swap."""

    id: str
    item_id: Optional[str] = None
    item_title: Optional[str] = None
    item_image_url: Optional[str] = None
    role: Literal["gave", "got"]
    completed_at: Optional[str] = None


class Login(BaseModel):
    email: str
    password: str


class AuthResponse(BaseModel):
    token: str
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    user: UserOut
