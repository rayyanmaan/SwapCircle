"""Pickup spots: where students can meet (Pickup card).

- GET /pickup-spots?university=   the spots for a university, or the default list
"""

from typing import Optional

from fastapi import APIRouter, Query

from config_defaults.pickup_spots import pickup_spots_for

router = APIRouter(tags=["pickup"])


@router.get("/pickup-spots")
async def get_pickup_spots(university: Optional[str] = Query(default=None, max_length=200)):
    return {"spots": pickup_spots_for(university)}
