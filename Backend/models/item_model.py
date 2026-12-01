"""Pydantic models for items.
"""
from pydantic import BaseModel, validator
from typing import Optional, List

from config_defaults.credit_config import (
    CREDIT_LISTING_MAX,
    CREDIT_LISTING_MIN,
    LISTING_TYPE_CREDITS,
    LISTING_TYPES,
    MONEY_LISTING_MAX,
    MONEY_LISTING_MIN,
)


class ImageOut(BaseModel):
    id: str
    url: str


REACH_VALUES = {"local", "radius"}


class ItemCreate(BaseModel):
    title: str
    description: Optional[str] = None
    category: Optional[str] = None
    size: Optional[str] = None
    location: Optional[str] = None
    university: Optional[str] = None
    campus: Optional[str] = None
    campus_lat: Optional[float] = None
    campus_lng: Optional[float] = None
    reach: str = "local"
    reach_km: int = 0
    condition: Optional[str] = None
    branded: Optional[str] = "No"
    credits: Optional[float] = 1.0
    listing_type: str = LISTING_TYPE_CREDITS
    money_price: Optional[float] = None

    @validator("reach")
    def _validate_reach(cls, v):
        if v not in REACH_VALUES:
            raise ValueError(f"reach must be one of: {', '.join(REACH_VALUES)}")
        return v

    @validator("listing_type")
    def _validate_listing_type(cls, v):
        if v not in LISTING_TYPES:
            allowed = ", ".join(sorted(LISTING_TYPES))
            raise ValueError(
                f"listing_type must be one of: {allowed}"
            )
        return v

    @validator("credits", always=True)
    def _validate_credits(cls, v, values):
        listing_type = values.get("listing_type", LISTING_TYPE_CREDITS)
        # Credits are required for credits-only and both listings.
        # For money-only listings the field is ignored.
        if listing_type in ("credits", "both"):
            if v is None:
                raise ValueError(
                    "credits is required for this listing type"
                )
            if v < CREDIT_LISTING_MIN or v > CREDIT_LISTING_MAX:
                raise ValueError(
                    f"credits must be between {CREDIT_LISTING_MIN} "
                    f"and {CREDIT_LISTING_MAX}"
                )
        return v

    @validator("money_price", always=True)
    def _validate_money_price(cls, v, values):
        listing_type = values.get("listing_type", LISTING_TYPE_CREDITS)
        if listing_type in ("money", "both"):
            if v is None:
                raise ValueError(
                    "money_price is required for this listing type"
                )
            if v < MONEY_LISTING_MIN or v > MONEY_LISTING_MAX:
                raise ValueError(
                    f"money_price must be between "
                    f"${MONEY_LISTING_MIN:.2f} and "
                    f"${MONEY_LISTING_MAX:.2f}"
                )
        else:
            # For credits-only listings, money_price is dropped.
            return None
        return v


class ItemUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    size: Optional[str] = None
    location: Optional[str] = None
    university: Optional[str] = None
    campus: Optional[str] = None
    campus_lat: Optional[float] = None
    campus_lng: Optional[float] = None
    reach: Optional[str] = None
    reach_km: Optional[int] = None
    condition: Optional[str] = None
    branded: Optional[str] = None
    credits: Optional[float] = None
    status: Optional[str] = None
    listing_type: Optional[str] = None
    money_price: Optional[float] = None

    @validator("listing_type")
    def _validate_listing_type(cls, v):
        if v is None:
            return v
        if v not in LISTING_TYPES:
            allowed = ", ".join(sorted(LISTING_TYPES))
            raise ValueError(
                f"listing_type must be one of: {allowed}"
            )
        return v

    @validator("credits")
    def _validate_credits(cls, v):
        if v is None:
            return v
        if v < CREDIT_LISTING_MIN or v > CREDIT_LISTING_MAX:
            raise ValueError(
                f"credits must be between {CREDIT_LISTING_MIN} "
                f"and {CREDIT_LISTING_MAX}"
            )
        return v

    @validator("money_price")
    def _validate_money_price(cls, v):
        if v is None:
            return v
        if v < MONEY_LISTING_MIN or v > MONEY_LISTING_MAX:
            raise ValueError(
                f"money_price must be between "
                f"${MONEY_LISTING_MIN:.2f} and "
                f"${MONEY_LISTING_MAX:.2f}"
            )
        return v


class ItemOut(ItemCreate):
    id: str
    owner_id: Optional[str] = None
    status: str = "available"
    images: List[ImageOut] = []

    class Config:
        # Silently ignore location_geo (internal MongoDB GeoJSON field)
        extra = "ignore"
