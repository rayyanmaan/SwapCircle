"""Rating stats come from swap reviews only; old pair ratings are ignored."""
import asyncio
from datetime import datetime
from unittest.mock import patch

import pytest

from services import rating_service
from tests.fake_mongo import FakeDB


@pytest.fixture
def db():
    fake = FakeDB()
    with patch("services.rating_service.get_db", return_value=fake):
        yield fake


def _review(db, stars, rated="u2", swap="s1", rater="u1"):
    db["ratings"].docs.append(
        {
            "swap_request_id": swap,
            "rater_user_id": rater,
            "rated_user_id": rated,
            "stars": stars,
            "created_at": datetime(2026, 12, 1),
        }
    )


def _pair_rating(db, stars, rated="u2", rater="u9"):
    """An old pair rating: no swap_request_id."""
    db["ratings"].docs.append(
        {"rater_user_id": rater, "rated_user_id": rated, "stars": stars, "created_at": datetime(2025, 1, 1)}
    )


def _stats(user_id="u2"):
    return asyncio.run(rating_service.get_user_rating_stats(user_id))


def test_no_reviews(db):
    assert _stats() == {
        "average_rating": 0.0,
        "total_ratings": 0,
        "rating_breakdown": {1: 0, 2: 0, 3: 0, 4: 0, 5: 0},
    }


def test_average_count_and_breakdown_from_swap_reviews(db):
    _review(db, 5, swap="s1")
    _review(db, 4, swap="s2")
    _review(db, 4, swap="s3")

    stats = _stats()
    assert stats["average_rating"] == 4.33
    assert stats["total_ratings"] == 3
    assert stats["rating_breakdown"] == {1: 0, 2: 0, 3: 0, 4: 2, 5: 1}


def test_old_pair_ratings_are_not_counted(db):
    _pair_rating(db, 1)
    _pair_rating(db, 1, rater="u8")
    _review(db, 5)

    stats = _stats()
    assert stats["average_rating"] == 5.0
    assert stats["total_ratings"] == 1


def test_only_pair_ratings_counts_as_no_reviews(db):
    _pair_rating(db, 4)
    assert _stats()["total_ratings"] == 0


def test_reviews_of_other_people_are_not_counted(db):
    _review(db, 1, rated="someone_else")
    _review(db, 5)
    assert _stats()["total_ratings"] == 1


def test_a_stored_null_swap_id_is_not_a_review(db):
    db["ratings"].docs.append({"swap_request_id": None, "rated_user_id": "u2", "stars": 1})
    assert _stats()["total_ratings"] == 0
