"""Reviews after a swap: who can leave one, when, and how many."""

import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from pymongo.errors import DuplicateKeyError

from services import rating_service
from tests.swap_world import SwapWorld


@pytest.fixture
def world():
    with SwapWorld(item_credits=3.0) as w:
        yield w


def _completed(world):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    assert world.confirm(request_id).status_code == 200
    return request_id


def _review(world, request_id, user, stars=5, text=None):
    body = {"swap_request_id": request_id, "stars": stars}
    if text is not None:
        body["text"] = text
    return world.call("POST", "/ratings", user, json=body)


def _reviews(world):
    return world.db["ratings"].docs


# ---- who and when -------------------------------------------------------------


def test_the_buyer_reviews_the_owner(world):
    request_id = _completed(world)

    res = _review(world, request_id, "buyer", stars=4, text="Easy pickup")

    assert res.status_code == 201
    body = res.json()
    assert (body["rater_user_id"], body["rated_user_id"]) == ("buyer", "owner")
    assert body["stars"] == 4 and body["text"] == "Easy pickup"
    assert body["swap_request_id"] == request_id
    assert body["item_title"] == "Olive jacket"
    assert body["created_at"]


def test_the_owner_reviews_the_buyer(world):
    request_id = _completed(world)

    res = _review(world, request_id, "owner", stars=5)

    assert res.status_code == 201
    assert (res.json()["rater_user_id"], res.json()["rated_user_id"]) == ("owner", "buyer")


def test_both_people_can_review_the_same_swap(world):
    request_id = _completed(world)
    assert _review(world, request_id, "buyer").status_code == 201
    assert _review(world, request_id, "owner").status_code == 201
    assert len(_reviews(world)) == 2


def test_someone_outside_the_swap_is_refused(world):
    request_id = _completed(world)
    res = _review(world, request_id, "third")
    assert res.status_code == 403
    assert _reviews(world) == []


@pytest.mark.parametrize("stage", ["pending", "approved"])
def test_a_swap_that_isnt_completed_is_refused(world, stage):
    request_id = world.request_swap()
    if stage == "approved":
        assert world.approve(request_id).status_code == 200

    for user in ("buyer", "owner"):
        assert _review(world, request_id, user).status_code == 400
    assert _reviews(world) == []


@pytest.mark.parametrize("ending", ["rejected", "cancelled", "declined_at_pickup"])
def test_a_swap_that_ended_without_completing_is_refused(world, ending):
    request_id = world.request_swap()
    if ending == "rejected":
        world.call("POST", f"/swaps/items/{world.item_id}/requests/{request_id}/reject", "owner")
    elif ending == "cancelled":
        world.call("POST", f"/swaps/items/{world.item_id}/cancel", "buyer")
    else:
        assert world.approve(request_id).status_code == 200
        assert world.decline(request_id).status_code == 200
    assert world.swap_doc(request_id)["status"] == ending

    assert _review(world, request_id, "buyer").status_code == 400
    assert _reviews(world) == []


def test_an_unknown_swap_is_404(world):
    from bson import ObjectId

    assert _review(world, str(ObjectId()), "buyer").status_code == 404


def test_reviewing_needs_a_login(world):
    request_id = _completed(world)
    res = world.call("POST", "/ratings", json={"swap_request_id": request_id, "stars": 5})
    assert res.status_code == 401


def test_you_cant_review_yourself(world):
    """A swap whose buyer is also its owner (bad data) can't be reviewed."""
    request_id = _completed(world)
    world.db["swap_requests"].docs[0]["owner_id"] = "buyer"

    res = _review(world, request_id, "buyer")

    assert res.status_code == 400
    assert _reviews(world) == []


# ---- once per person per swap ---------------------------------------------------


def test_a_second_review_by_the_same_person_is_409(world):
    request_id = _completed(world)
    assert _review(world, request_id, "buyer", stars=5).status_code == 201

    again = _review(world, request_id, "buyer", stars=1, text="changed my mind")

    assert again.status_code == 409
    assert len(_reviews(world)) == 1
    assert _reviews(world)[0]["stars"] == 5


def test_two_reviews_at_the_same_moment_are_409_not_500(world):
    """The unique index turns the second insert away."""
    request_id = _completed(world)
    with patch.object(
        world.db["ratings"], "insert_one", AsyncMock(side_effect=DuplicateKeyError("E11000"))
    ):
        assert _review(world, request_id, "buyer").status_code == 409


def test_reviews_of_different_swaps_between_the_same_people_are_separate(world):
    first = _completed(world)
    world.db["items"].docs[0]["status"] = "available"  # listed again
    second = _completed(world)

    assert _review(world, first, "buyer").status_code == 201
    assert _review(world, second, "buyer").status_code == 201
    assert len(_reviews(world)) == 2


def test_there_is_no_way_to_edit_or_delete_a_review(world):
    request_id = _completed(world)
    review_id = _review(world, request_id, "buyer").json()["id"]

    for method in ("PUT", "PATCH", "DELETE"):
        res = world.call(method, f"/ratings/{review_id}", "buyer", json={"stars": 1})
        assert res.status_code in (404, 405)
    assert _reviews(world)[0]["stars"] == 5


# ---- stars and text ---------------------------------------------------------------


@pytest.mark.parametrize("stars", [0, 6, -1, 2.5, "five", None])
def test_bad_stars_are_422(world, stars):
    request_id = _completed(world)
    res = world.call("POST", "/ratings", "buyer", json={"swap_request_id": request_id, "stars": stars})
    assert res.status_code == 422
    assert _reviews(world) == []


def test_a_comment_over_300_characters_is_422(world):
    request_id = _completed(world)
    assert _review(world, request_id, "buyer", text="x" * 301).status_code == 422
    assert _review(world, request_id, "buyer", text="x" * 300).status_code == 201


def test_the_comment_is_optional_and_trimmed(world):
    request_id = _completed(world)
    assert _review(world, request_id, "buyer", text="   ").json()["text"] is None
    assert _review(world, request_id, "owner", text="  Lovely jacket  ").json()["text"] == "Lovely jacket"


def test_the_comment_is_stored_as_written_not_as_markup(world):
    """Shown as plain text: stored exactly as typed, never interpreted."""
    request_id = _completed(world)
    text = "<b>great</b> <script>alert(1)</script>"
    assert _review(world, request_id, "buyer", text=text).json()["text"] == text


def test_a_missing_swap_id_is_422(world):
    assert world.call("POST", "/ratings", "buyer", json={"stars": 5}).status_code == 422


def test_the_review_keeps_the_item_title_if_the_item_is_deleted(world):
    request_id = _completed(world)
    _review(world, request_id, "buyer")
    world.db["items"].docs.clear()

    reviews = asyncio.run(rating_service.get_user_reviews("owner"))
    assert reviews[0]["item_title"] == "Olive jacket"


# ---- the index ---------------------------------------------------------------------


def test_the_unique_index_covers_only_swap_reviews(world):
    asyncio.run(rating_service.ensure_rating_indexes())

    keys, options = world.db["ratings"].indexes[0]
    assert keys == [("swap_request_id", 1), ("rater_user_id", 1)]
    assert options["unique"] is True
    assert options["partialFilterExpression"] == {"swap_request_id": {"$type": "string"}}
