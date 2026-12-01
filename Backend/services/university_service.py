"""University collection helpers: seeding, search, and fuzzy dedup suggestions."""

import asyncio
import httpx
from typing import Optional
from rapidfuzz import fuzz

from database.connection import get_db

HIPOLABS_URL = "http://universities.hipolabs.com/search?name="
FUZZY_THRESHOLD = 85


def _collection():
    return get_db()["universities"]


async def seed_universities_if_empty() -> None:
    """Fetch the full Hipolabs dataset and seed the universities collection if empty.
    Runs as a background task — does not block app startup.
    """
    try:
        col = _collection()
        count = await col.count_documents({})
        if count > 0:
            print(f"[university_service] universities collection already has {count} docs, skipping seed.")
            return

        print("[university_service] Seeding universities collection from Hipolabs…")
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.get(HIPOLABS_URL)
            resp.raise_for_status()
            data = resp.json()

        if not data:
            print("[university_service] Hipolabs returned empty dataset, skipping seed.")
            return

        docs = [
            {
                "name": u.get("name", ""),
                "country": u.get("country", ""),
                "alpha_two_code": u.get("alpha_two_code", ""),
                "domains": u.get("domains", []),
                "web_pages": u.get("web_pages", []),
                "campuses": [],
                "verified": True,
                "created_by_user": False,
            }
            for u in data
            if u.get("name")
        ]

        if docs:
            await col.insert_many(docs, ordered=False)
            await col.create_index("name")
            await col.create_index([("name", "text")])
            print(f"[university_service] Seeded {len(docs)} universities.")
    except Exception as exc:
        print(f"[university_service] Seed failed (non-fatal): {exc}")


async def search_universities(q: str, limit: int = 10) -> list:
    """Return up to `limit` universities whose name contains `q` (case-insensitive)."""
    col = _collection()
    cursor = col.find(
        {"name": {"$regex": q, "$options": "i"}},
        {"_id": 0},
    ).limit(limit)
    return await cursor.to_list(length=limit)


async def nearby_universities(lat: float, lng: float, km: float) -> dict:
    """Return universities within `km` kilometres of (lat, lng).

    Uses a simple 2dsphere $nearSphere query if docs have location_geo,
    otherwise falls back to a haversine filter over all docs that have lat/lng.
    Returns count and list of names.
    """
    import math

    col = _collection()

    # Try geo query first (only works if any docs have location_geo)
    try:
        cursor = col.find(
            {
                "location_geo": {
                    "$nearSphere": {
                        "$geometry": {"type": "Point", "coordinates": [lng, lat]},
                        "$maxDistance": int(km * 1000),
                    }
                }
            },
            {"_id": 0, "name": 1, "country": 1},
        )
        results = await cursor.to_list(length=500)
        if results:
            return {"count": len(results), "universities": results, "km": km}
    except Exception:
        pass

    # Fallback: haversine over docs that have lat/lng stored
    R = 6371.0

    def haversine(lat1, lon1, lat2, lon2):
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
        return R * 2 * math.asin(math.sqrt(a))

    cursor = col.find({"lat": {"$exists": True}, "lng": {"$exists": True}}, {"_id": 0, "name": 1, "country": 1, "lat": 1, "lng": 1})
    all_docs = await cursor.to_list(length=None)
    nearby = [d for d in all_docs if haversine(lat, lng, d["lat"], d["lng"]) <= km]
    return {"count": len(nearby), "universities": nearby, "km": km}


async def suggest_university(name: str, country: str) -> dict:
    """User-submitted university. Fuzzy-deduplicate before inserting.

    Returns:
        {"match": True, "suggestion": <existing doc>}   — if a near-duplicate found
        {"match": False, "university": <new doc>}        — if inserted as unverified
    """
    col = _collection()

    # Pull all universities from the same country for comparison (keeps set small)
    cursor = col.find({"country": {"$regex": f"^{country}$", "$options": "i"}}, {"_id": 0, "name": 1, "country": 1})
    candidates = await cursor.to_list(length=None)

    for candidate in candidates:
        score = fuzz.token_sort_ratio(name.lower(), candidate["name"].lower())
        if score >= FUZZY_THRESHOLD:
            # Return the full existing document
            existing = await col.find_one({"name": candidate["name"]}, {"_id": 0})
            return {"match": True, "suggestion": existing}

    # No close match — insert as unverified user submission
    doc = {
        "name": name,
        "country": country,
        "alpha_two_code": "",
        "domains": [],
        "web_pages": [],
        "campuses": [],
        "verified": False,
        "created_by_user": True,
    }
    await col.insert_one(doc)
    doc.pop("_id", None)
    return {"match": False, "university": doc}
