"""University search and user-suggestion endpoints."""

from fastapi import APIRouter, Query, HTTPException, status
from pydantic import BaseModel

from services import university_service

router = APIRouter(prefix="/universities", tags=["universities"])


class UniversitySuggestRequest(BaseModel):
    name: str
    country: str


@router.get("/nearby")
async def nearby_universities(
    lat: float = Query(...),
    lng: float = Query(...),
    km: float = Query(10.0, ge=1, le=500),
):
    """Return universities within `km` km of the given coordinates."""
    return await university_service.nearby_universities(lat, lng, km)


@router.get("/search")
async def search_universities(q: str = Query(..., min_length=1)):
    """Return top 10 universities whose name matches the query string."""
    results = await university_service.search_universities(q)
    return results


@router.post("/suggest", status_code=status.HTTP_200_OK)
async def suggest_university(body: UniversitySuggestRequest):
    """Submit a university not found in the database.

    Runs fuzzy dedup (>85% name similarity + same country).
    Returns the existing entry if a near-duplicate is found,
    otherwise inserts an unverified entry and returns it.
    """
    if not body.name.strip():
        raise HTTPException(status_code=400, detail="name is required")
    if not body.country.strip():
        raise HTTPException(status_code=400, detail="country is required")

    return await university_service.suggest_university(body.name.strip(), body.country.strip())
