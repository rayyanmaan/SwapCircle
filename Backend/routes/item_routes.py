"""Item CRUD routes (file-backed storage + image handling).

This module handles basic item operations:
- Creating, reading, updating, and deleting items
- Uploading item images
- Locking/unlocking items for swap

Swap-related operations (request, approve, reject) have been moved to
swap_routes.py to follow separation of concerns (#cs162-separationofconcerns).

This implementation is local-only and meant for development. It uses
`Backend/services/storage_service.py` (JSON file storage) and
`Backend/services/image_service.py` (filesystem images).

This code follows #cs110-CodeReadability by using clear function names,
meaningful comments, consistent error messages, and helpful documentation.
"""

from typing import List, Optional
from datetime import datetime, timedelta
from uuid import uuid4
import json
import re

# Note: re module removed as it's no longer needed (credits parsing moved to swap_routes)


from fastapi import APIRouter, UploadFile, File, Body, HTTPException, Query, status, Request
from pydantic import ValidationError

from models.item_model import ItemCreate, ItemOut, ItemUpdate
from services import storage_service
from services import image_service, auth_service, credit_service, swap_service
from services.user_service import get_user_by_id
from config_defaults.sizes import listing_size_error
from config_defaults.credit_config import (
    CASH_LISTING_TYPES,
    CREDITS_PER_UPLOAD,
    LISTING_TYPE_CREDITS,
    UNLIMITED,
    get_tier,
)

# Note: swap_service is still imported here because get_item() checks for pending requests


router = APIRouter(prefix="/items", tags=["items"])


async def _ensure_no_active_swap(item_id: str, action: str) -> None:
    """Refuse to change an item while a request on it is pending or approved."""
    if await swap_service.get_active_requests_for_item(item_id):
        raise HTTPException(
            status_code=400,
            detail=f"You can't {action} this item while a swap on it is in progress.",
        )


@router.post("/", response_model=ItemOut, status_code=status.HTTP_201_CREATED)
async def create_item(
    request: Request,
    images: Optional[List[UploadFile]] = File(None),
):
    """Create a new item listing.

    This endpoint supports both JSON and multipart/form-data requests.
    For multipart requests, the item data should be in a form field named 'item'
    as a JSON string, with images in separate form fields.

    Upon successful creation, the user is automatically awarded 1 credit
    for uploading an item (using the item_upload transaction type).

    Args:
        request: FastAPI Request object containing item data and authentication
        images: Optional list of image files to upload with the item

    Returns:
        ItemOut: The created item with generated ID and image URLs

    Raises:
        HTTPException:
            - 401 if authentication fails
            - 400 if item payload is missing or invalid
            - 422 if validation fails
    """
    # Support JSON bodies and multipart/form-data with JSON in 'item' form field.
    # We parse manually to avoid FastAPI trying to parse Body() from multipart data.
    item = None
    ctype = request.headers.get("content-type", "")
    if ctype.startswith("application/json"):
        try:
            body = await request.json()
        except Exception as e:
            raise HTTPException(
                status_code=400, detail=f"Failed to parse JSON body: {str(e)}"
            )
        if body:
            try:
                item = ItemCreate(**body)
            except ValidationError as e:
                # Format Pydantic validation errors for better readability
                errors = []
                for error in e.errors():
                    field = " -> ".join(str(loc) for loc in error["loc"])
                    msg = error["msg"]
                    errors.append(f"{field}: {msg}")
                raise HTTPException(
                    status_code=422,
                    detail={
                        "message": "Validation error",
                        "errors": errors,
                        "received_data": body,
                    },
                )
            except Exception as e:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid item payload: {str(e)}. Received: {body}",
                )
    elif ctype.startswith("multipart/form-data"):
        # For multipart, try to get 'item' from form data as JSON string
        try:
            form_data = await request.form()
            item_str = form_data.get("item")
            if not item_str:
                raise HTTPException(
                    status_code=400,
                    detail="Missing 'item' field in form data. Expected JSON string in 'item' field.",
                )
            try:
                item_dict = json.loads(item_str)
            except json.JSONDecodeError as e:
                raise HTTPException(
                    status_code=400,
                    detail=f"Failed to parse 'item' field as JSON: {str(e)}. Received: {item_str[:100]}",
                )
            try:
                item = ItemCreate(**item_dict)
            except ValidationError as e:
                # Format Pydantic validation errors for better readability
                errors = []
                for error in e.errors():
                    field = " -> ".join(str(loc) for loc in error["loc"])
                    msg = error["msg"]
                    errors.append(f"{field}: {msg}")
                raise HTTPException(
                    status_code=422,
                    detail={
                        "message": "Validation error",
                        "errors": errors,
                        "received_data": item_dict,
                    },
                )
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(
                status_code=400,
                detail=f"Error processing multipart form data: {str(e)}",
            )
    else:
        # If content-type is not JSON or multipart, try to parse as JSON anyway
        try:
            body = await request.json()
            if body:
                try:
                    item = ItemCreate(**body)
                except ValidationError as e:
                    errors = []
                    for error in e.errors():
                        field = " -> ".join(str(loc) for loc in error["loc"])
                        msg = error["msg"]
                        errors.append(f"{field}: {msg}")
                    raise HTTPException(
                        status_code=422,
                        detail={
                            "message": "Validation error",
                            "errors": errors,
                            "received_data": body,
                        },
                    )
        except Exception:
            # If JSON parsing fails, we'll handle it below
            pass

    if item is None:
        raise HTTPException(
            status_code=400,
            detail="Item payload required. Expected JSON body with 'title' (required) and 'description' (optional) fields.",
        )

    # Require authentication and set owner_id from token
    # Using centralized auth helper to avoid code duplication (#cs162-separationofconcerns)
    owner_id = auth_service.get_user_id_from_request(request)

    size_error = listing_size_error(item.category, item.size)
    if size_error:
        raise HTTPException(status_code=422, detail=size_error)

    # Tier-based enforcement: cash listings + listing cap
    owner = await get_user_by_id(owner_id)
    if not owner:
        raise HTTPException(status_code=404, detail="user not found")
    tier = get_tier(owner.get("membership_tier"))

    if item.listing_type in CASH_LISTING_TYPES and not tier.get(
        "can_list_for_money"
    ):
        raise HTTPException(
            status_code=403,
            detail=(
                "Listing items for money is available on the Circle "
                "tier. Upgrade to list for cash."
            ),
        )

    listing_cap = tier.get("listing_cap")
    if listing_cap is not UNLIMITED:
        existing_items = await storage_service.list_items(owner_id=owner_id)
        active_count = sum(
            1
            for it in existing_items
            if it.get("status") in ("available", "pending", "locked")
        )
        if active_count >= listing_cap:
            raise HTTPException(
                status_code=403,
                detail=(
                    f"You've reached your active listing cap "
                    f"({listing_cap} on the {tier['name']} tier). "
                    f"Upgrade your membership to list more."
                ),
            )

    item_id = str(uuid4())
    images_out = []
    if images:
        try:
            for up in images:
                url, img_id = await image_service.upload_image(up)
                images_out.append({"id": img_id, "url": url})
        except HTTPException:
            # Re-raise HTTPExceptions (validation errors, etc.)
            raise
        except Exception as e:
            # Wrap other exceptions (like Firebase errors) in HTTPException
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to upload image: {str(e)}",
            )

    stored = {
        "id": item_id,
        "title": item.title,
        "description": item.description,
        "category": item.category,
        "size": item.size,
        "location": item.location,
        "university": item.university,
        "campus": item.campus,
        "campus_lat": item.campus_lat,
        "campus_lng": item.campus_lng,
        "reach": item.reach,
        "reach_km": item.reach_km,
        "condition": item.condition,
        "branded": item.branded,
        "credits": item.credits,
        "listing_type": item.listing_type,
        "money_price": item.money_price,
        "owner_id": owner_id,
        "status": "available",
        "images": images_out,
    }
    # Store GeoJSON Point for 2dsphere queries (lng first — MongoDB convention)
    if item.campus_lat is not None and item.campus_lng is not None:
        stored["location_geo"] = {
            "type": "Point",
            "coordinates": [item.campus_lng, item.campus_lat],
        }
    await storage_service.upsert_item(stored)

    # Award credits to the user for uploading an item.
    # Earn rate comes from credit_config (flat across all items).
    from utils.constants import TRANSACTION_TYPE_ITEM_UPLOAD

    try:
        new_balance = await credit_service.add_credits(
            user_id=owner_id,
            amount=CREDITS_PER_UPLOAD,
            transaction_type=TRANSACTION_TYPE_ITEM_UPLOAD,
            description=f"Credits awarded for uploading item: {item.title}",
        )
        print(
            f"Awarded {CREDITS_PER_UPLOAD} credit(s) to user {owner_id}. "
            f"New balance: {new_balance}"
        )
    except Exception as e:
        # Log the error but don't fail the item creation
        import traceback

        print(f"ERROR: Failed to award credits to user {owner_id}: {str(e)}")
        print(traceback.format_exc())
    return ItemOut(**stored)


@router.get("/", response_model=List[ItemOut])
async def list_items(
    request: Request,
    owner_id: str = None,
    status: str = None,
    university: Optional[str] = None,
    campus: Optional[str] = None,
    campuses: Optional[str] = None,  # comma-separated list for $in match
    size: Optional[List[str]] = Query(None),  # repeat for more than one size
):
    """
    List items with optional filtering.

    - owner_id, status, university, campus: exact-match filters
    - If the requesting user has campus_lat/lng set, also returns radius items
      within reach_km of the user's campus (in addition to same-campus items).
    """
    from database.connection import get_db

    db = get_db()
    items_col = db["items"]

    # Build base MongoDB query
    query: dict = {}
    if owner_id:
        query["owner_id"] = owner_id
    if status:
        query["status"] = status
    if university:
        query["university"] = university
    sizes = [v for v in (size or []) if v]
    if sizes:
        query["size"] = {"$in": sizes}

    # campuses=$in filter (comma-separated campus names from radius browse)
    if campuses:
        campus_list = [c.strip() for c in campuses.split(',') if c.strip()]
        if campus_list:
            query["campus"] = {"$in": campus_list}

    # Try to resolve requesting user's campus coordinates for geo filtering
    user_lat: Optional[float] = None
    user_lng: Optional[float] = None
    user_campus: Optional[str] = None

    try:
        req_user_id = auth_service.get_user_id_from_request(request)
        user_doc = await get_user_by_id(req_user_id)
        if user_doc:
            user_lat = user_doc.get("campus_lat")
            user_lng = user_doc.get("campus_lng")
            user_campus = user_doc.get("campus")
    except Exception:
        pass  # Unauthenticated requests get no geo boost

    # Geo-aware filtering when user has a campus location and no explicit campus filter
    campus_already_set = "campus" in query  # set by campuses=$in above
    if campus:
        query["campus"] = campus  # exact string overrides $in
        cursor = items_col.find(query)
        rows = await cursor.to_list(length=None)
    elif campus_already_set:
        # campuses=$in was set — skip geo logic, just run the query
        cursor = items_col.find(query)
        rows = await cursor.to_list(length=None)
    elif user_lat is not None and user_lng is not None:
        # Same-campus items (fast path)
        same_campus_query = {**query}
        if user_campus:
            same_campus_query["campus"] = user_campus
        same_cursor = items_col.find(same_campus_query)
        same_rows = await same_cursor.to_list(length=None)

        # Radius items from other campuses at this university
        radius_query = {
            **query,
            "reach": "radius",
            "location_geo": {
                "$nearSphere": {
                    "$geometry": {"type": "Point", "coordinates": [user_lng, user_lat]},
                    "$maxDistance": 100_000,  # upper cap 100 km; per-item reach_km enforced below
                }
            },
        }
        if user_campus:
            radius_query["campus"] = {"$ne": user_campus}  # avoid duplicates
        try:
            radius_cursor = items_col.find(radius_query)
            radius_rows = await radius_cursor.to_list(length=None)
            # Enforce each item's own reach_km
            import math

            def _haversine_km(lat1, lng1, lat2, lng2):
                R = 6371
                dlat = math.radians(lat2 - lat1)
                dlng = math.radians(lng2 - lng1)
                a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng / 2) ** 2
                return R * 2 * math.asin(math.sqrt(a))

            radius_rows = [
                r for r in radius_rows
                if r.get("reach_km", 0) > 0
                and r.get("campus_lat") is not None
                and r.get("campus_lng") is not None
                and _haversine_km(user_lat, user_lng, r["campus_lat"], r["campus_lng"]) <= r["reach_km"]
            ]
        except Exception:
            radius_rows = []

        # Merge, deduplicate by id
        seen = set()
        rows = []
        for r in same_rows + radius_rows:
            rid = str(r.get("id") or r.get("_id", ""))
            if rid not in seen:
                seen.add(rid)
                rows.append(r)
    else:
        # No geo context — plain query
        if campus:
            query["campus"] = campus
        cursor = items_col.find(query)
        rows = await cursor.to_list(length=None)

    # Convert _id if present
    for r in rows:
        if "_id" in r:
            r["id"] = str(r.pop("_id"))

    # Mark pending status from swap requests
    for item in rows:
        if item.get("status") == "available":
            pending_requests = await swap_service.get_pending_requests_for_item(item.get("id"))
            if pending_requests:
                item["status"] = "pending"

    return [ItemOut(**r) for r in rows]


@router.get("/universities")
async def list_universities():
    """Return distinct universities with count of available items each."""
    rows = await storage_service.list_items()
    counts: dict = {}
    for item in rows:
        uni = item.get("university")
        if not uni:
            continue
        if item.get("status") == "available":
            counts[uni] = counts.get(uni, 0) + 1
    return [{"university": uni, "item_count": count} for uni, count in sorted(counts.items())]


@router.get("/{item_id}", response_model=ItemOut)
async def get_item(item_id: str):
    """Get a single item by ID.

    The item's status will be automatically updated to 'pending' if there
    are any pending swap requests for this item, providing accurate
    availability information.

    Args:
        item_id: The unique identifier of the item to retrieve

    Returns:
        ItemOut: The requested item

    Raises:
        HTTPException: 404 if item not found
    """
    it = await storage_service.get_item(item_id)
    if not it:
        raise HTTPException(status_code=404, detail="item not found")

    # Check for pending requests and update status if needed
    if it.get("status") == "available":
        pending_requests = await swap_service.get_pending_requests_for_item(item_id)
        if len(pending_requests) > 0:
            it["status"] = "pending"

    return ItemOut(**it)


@router.patch("/{item_id}", response_model=ItemOut)
async def update_item(
    item_id: str,
    patch: Optional[dict] = Body(None),
    images: Optional[List[UploadFile]] = File(None),
    request: Request = None,
):
    """Update an existing item.

    Only the item owner can update their items. This endpoint supports
    partial updates (PATCH semantics) - only provided fields will be updated.
    New images can be added by including them in the request. Existing images
    can be removed by specifying which image IDs to keep in the keepImageIds field.

    This endpoint supports both JSON and multipart/form-data requests.
    For multipart requests, the item data should be in a form field named 'item'
    as a JSON string, with images in separate form fields.

    Args:
        item_id: The unique identifier of the item to update
        patch: Optional dictionary containing fields to update (title, description, status, keepImageIds)
        images: Optional list of new image files to add to the item
        request: FastAPI Request object containing authentication header

    Patch Fields:
        keepImageIds (list[str], optional): List of existing image IDs to keep.
            Images not in this list will be removed from the item.

    Returns:
        ItemOut: The updated item with modified images array

    Raises:
        HTTPException:
            - 401 if authentication fails
            - 403 if user is not the item owner
            - 404 if item not found
            - 400 if patch payload is missing
    """
    it = await storage_service.get_item(item_id)
    if not it:
        raise HTTPException(status_code=404, detail="item not found")
    # Require authentication and ensure the caller is the owner
    token_user_id = auth_service.get_user_id_from_request(request)
    # If item has an owner, only allow owner to modify
    if it.get("owner_id") and it.get("owner_id") != token_user_id:
        raise HTTPException(status_code=403, detail="forbidden")

    # Credit hold: a buyer's credits are held against this item, so the listing
    # must not change under them while the swap is in progress.
    await _ensure_no_active_swap(item_id, "edit")

    # Support JSON bodies and multipart/form-data with JSON in 'item' form field.
    # We parse manually to avoid FastAPI trying to parse Body() from multipart data.
    patch_data = patch
    if request is not None:
        ctype = request.headers.get("content-type", "")
        if ctype.startswith("application/json"):
            try:
                patch_data = await request.json()
            except Exception:
                patch_data = patch
        elif ctype.startswith("multipart/form-data"):
            # For multipart, try to get 'item' from form data as JSON string
            try:
                form_data = await request.form()
                item_str = form_data.get("item")
                if item_str:
                    try:
                        patch_data = json.loads(item_str)
                    except json.JSONDecodeError as e:
                        raise HTTPException(
                            status_code=400,
                            detail=f"Failed to parse 'item' field as JSON: {str(e)}",
                        )
                # If no 'item' field in multipart and patch is None, that's an error
                elif patch is None:
                    raise HTTPException(
                        status_code=400,
                        detail="Missing 'item' field in form data for multipart request",
                    )
            except HTTPException:
                raise
            except Exception as e:
                # If form parsing fails, try to continue with patch if provided
                if patch is None:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Error processing multipart form data: {str(e)}",
                    )

    if patch_data is None:
        raise HTTPException(status_code=400, detail="patch payload required")

    if "title" in patch_data:
        it["title"] = patch_data.get("title")
    if "description" in patch_data:
        it["description"] = patch_data.get("description")
    if "category" in patch_data:
        it["category"] = patch_data.get("category")
    if "size" in patch_data:
        it["size"] = patch_data.get("size")
    if "location" in patch_data:
        it["location"] = patch_data.get("location")
    if "condition" in patch_data:
        it["condition"] = patch_data.get("condition")
    if "branded" in patch_data:
        it["branded"] = patch_data.get("branded")
    if "credits" in patch_data:
        it["credits"] = patch_data.get("credits")
    if "status" in patch_data:
        it["status"] = patch_data.get("status")
    if "listing_type" in patch_data:
        new_type = patch_data.get("listing_type")
        # Gate cash-listing changes to Circle tier
        if new_type in CASH_LISTING_TYPES:
            owner = await get_user_by_id(token_user_id)
            tier = get_tier(owner.get("membership_tier") if owner else None)
            if not tier.get("can_list_for_money"):
                raise HTTPException(
                    status_code=403,
                    detail=(
                        "Listing items for money is available on the "
                        "Circle tier."
                    ),
                )
        it["listing_type"] = new_type
        # If switching back to credits-only, drop any money price
        if new_type == LISTING_TYPE_CREDITS:
            it["money_price"] = None
    if "money_price" in patch_data:
        it["money_price"] = patch_data.get("money_price")

    # A listing's size must come from its category's list. Any edit to the
    # listing's details checks it, so items the size migration set to "Other"
    # (or older free-text sizes) must pick a listed size on their next edit.
    # A status-only change is not a listing edit and is left alone.
    if set(patch_data) - {"status"}:
        size_error = listing_size_error(it.get("category"), it.get("size"))
        if size_error:
            raise HTTPException(status_code=422, detail=size_error)

    # Handle image updates: keep only specified existing images + add new ones
    if "keepImageIds" in patch_data:
        keep_ids = patch_data.get("keepImageIds", [])
        if isinstance(keep_ids, list):
            # Filter existing images to keep only those in keepImageIds
            existing_images = it.get("images", [])
            kept_images = [img for img in existing_images if img.get("id") in keep_ids]
            it["images"] = kept_images
    
    # Add new images if provided
    if images:
        for up in images:
            url, img_id = await image_service.upload_image(up)
            it.setdefault("images", []).append({"id": img_id, "url": url})

    await storage_service.upsert_item(it)
    return ItemOut(**it)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(item_id: str, request: Request):
    """Delete an item and all associated images.

    Anti-fraud measure: If the item is 'available', the user loses the credit
    they earned for uploading it. If the item is 'pending', 'swapped', or 'locked',
    no credits are deducted because the user legitimately earned those credits
    from someone purchasing/swapping with their item.

    This prevents users from creating items to farm credits and then deleting them.

    Args:
        item_id: The unique identifier of the item to delete
        request: FastAPI Request object containing authentication header

    Returns:
        None (204 No Content on success)

    Raises:
        HTTPException:
            - 401 if authentication fails
            - 403 if user is not the item owner
            - 404 if item not found
    """
    # Require authentication and verify ownership
    user_id = auth_service.get_user_id_from_request(request)

    it = await storage_service.get_item(item_id)
    if not it:
        raise HTTPException(status_code=404, detail="item not found")

    # Verify the user is the owner
    item_owner_id = it.get("owner_id")
    if not item_owner_id or item_owner_id != user_id:
        raise HTTPException(status_code=403, detail="Only the item owner can delete this item")

    # Credit hold: never delete an item a buyer has credits held against.
    await _ensure_no_active_swap(item_id, "delete")

    # Anti-fraud: Only deduct credits if item is still available
    # If item is pending/swapped/locked, the credits were earned legitimately
    item_status = it.get("status", "available")
    credits_to_deduct = it.get("credits", 1.0)

    if item_status == "available":
        # Deduct the upload credit since the item was never actually swapped
        try:
            from utils.constants import TRANSACTION_TYPE_ITEM_DELETION
            await credit_service.deduct_credits(
                user_id=user_id,
                amount=credits_to_deduct,
                transaction_type=TRANSACTION_TYPE_ITEM_DELETION,
                description=f"Credits deducted for deleting available item: {it.get('title')}"
            )
        except Exception as e:
            # Log error but still allow deletion
            import traceback
            print(f"WARNING: Failed to deduct credits for deleted item {item_id}: {str(e)}")
            print(traceback.format_exc())
    else:
        # Item is pending/swapped/locked - user earned these credits legitimately
        # Don't deduct them
        print(f"Item {item_id} has status '{item_status}' - not deducting credits on deletion")

    # Delete item images
    for img in it.get("images", []):
        try:
            await image_service.delete_image(img.get("id"))
        except Exception as e:
            # Log error but continue with deletion
            print(f"WARNING: Failed to delete image {img.get('id')}: {str(e)}")

    # Delete the item itself
    await storage_service.delete_item(item_id)
    return None


@router.post("/{item_id}/lock", status_code=status.HTTP_200_OK)
async def lock_item(item_id: str, request: Request):
    """Lock an item for swap/purchase.

    Locking an item reserves it for the authenticated user, preventing
    other users from requesting it. Users cannot lock their own items.

    Args:
        item_id: The unique identifier of the item to lock
        request: FastAPI Request object containing authentication header

    Returns:
        Dictionary with status confirmation

    Raises:
        HTTPException:
            - 401 if authentication fails
            - 403 if user tries to lock their own item
            - 404 if item not found
            - 400 if item is already locked
    """
    # Require authentication using centralized auth helper
    user_id = auth_service.get_user_id_from_request(request)

    it = await storage_service.get_item(item_id)
    if not it:
        raise HTTPException(status_code=404, detail="item not found")
    # Prevent users from locking their own items
    item_owner_id = it.get("owner_id")
    if item_owner_id and item_owner_id == user_id:
        raise HTTPException(
            status_code=403, detail="You cannot swap or purchase your own items"
        )

    if it.get("status") == "locked":
        raise HTTPException(status_code=400, detail="already locked")
    # Only an available item can be locked; locking (and later unlocking) an
    # item mid-swap would put it back on the app while credits are held.
    if it.get("status") != "available":
        raise HTTPException(status_code=400, detail="item is not available")
    it["status"] = "locked"
    # Set lock metadata so clients can show expiry and who locked it
    it["locked_by"] = user_id
    it["locked_until"] = (datetime.utcnow() + timedelta(hours=24)).isoformat()
    await storage_service.upsert_item(it)
    return {"status": "locked"}


@router.post("/{item_id}/unlock", status_code=status.HTTP_200_OK)
async def unlock_item(item_id: str, request: Request):
    """Unlock an item.

    Only the item owner can unlock their own items. This makes the item
    available again for other users to request.

    Args:
        item_id: The unique identifier of the item to unlock
        request: FastAPI Request object containing authentication header

    Returns:
        Dictionary with status confirmation

    Raises:
        HTTPException:
            - 401 if authentication fails
            - 403 if user is not the item owner
            - 404 if item not found
            - 400 if item is not currently locked
    """
    # Require authentication using centralized auth helper
    user_id = auth_service.get_user_id_from_request(request)

    it = await storage_service.get_item(item_id)
    if not it:
        raise HTTPException(status_code=404, detail="item not found")
    # Only the owner can unlock their own items
    item_owner_id = it.get("owner_id")
    if item_owner_id and item_owner_id != user_id:
        raise HTTPException(
            status_code=403, detail="Only the item owner can unlock this item"
        )

    if it.get("status") != "locked":
        raise HTTPException(status_code=400, detail="not locked")

    it["status"] = "available"
    # Clear lock metadata
    it.pop("locked_until", None)
    it.pop("locked_by", None)
    await storage_service.upsert_item(it)
    return {"status": "available"}
