"""Rating routes: reviews after a completed swap.

The old POST /ratings/{rated_user_id} (one editable rating per pair of
people, given without a swap) and GET /ratings/{rated_user_id}/my-rating are
retired.
"""
from fastapi import APIRouter, HTTPException, Request, status

from models.rating_model import ReviewCreate, ReviewOut, UserRatingStats
from services import auth_service, rating_service

router = APIRouter(prefix="/ratings", tags=["Ratings"])


def review_out(doc: dict) -> ReviewOut:
    return ReviewOut(
        id=doc["id"],
        swap_request_id=doc["swap_request_id"],
        rater_user_id=doc["rater_user_id"],
        rated_user_id=doc["rated_user_id"],
        stars=doc["stars"],
        text=doc.get("text"),
        item_id=doc.get("item_id"),
        item_title=doc.get("item_title"),
        created_at=doc["created_at"],
    )


@router.post("", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
async def leave_review(review: ReviewCreate, request: Request):
    """Review the other person on a completed swap.

    403 if you weren't in the swap, 400 if it isn't completed (or you'd be
    reviewing yourself), 409 if you've already reviewed it, 422 for bad stars
    or a comment over 300 characters.
    """
    rater_user_id = auth_service.get_user_id_from_request(request)
    try:
        doc = await rating_service.create_review(
            rater_user_id=rater_user_id,
            swap_request_id=review.swap_request_id,
            stars=review.stars,
            text=review.text,
        )
    except rating_service.ReviewError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)
    return review_out(doc)


@router.get("/{rated_user_id}/stats", response_model=UserRatingStats)
async def get_rating_stats(rated_user_id: str):
    """Average stars and number of reviews, from swap reviews only.

    Public endpoint - no authentication required.
    """
    stats = await rating_service.get_user_rating_stats(rated_user_id)

    return UserRatingStats(
        average_rating=stats["average_rating"],
        total_ratings=stats["total_ratings"],
        rating_breakdown=stats.get("rating_breakdown")
    )
