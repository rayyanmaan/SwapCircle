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


def test_another_spelling_of_the_swap_id_is_the_same_swap(world):
    """The swap lookup accepts its id in either case; the review is stored
    under the swap's own id, so the second spelling is still a duplicate."""
    request_id = _completed(world)
    assert request_id.upper() != request_id

    assert _review(world, request_id.upper(), "buyer").status_code == 201

    stored = _reviews(world)
    assert len(stored) == 1 and stored[0]["swap_request_id"] == request_id
    assert world.call("GET", f"/swaps/requests/{request_id}/my-review", "buyer").json()["reviewed"] is True
    assert world.call("GET", f"/swaps/requests/{request_id.upper()}/my-review", "buyer").json()["reviewed"] is True
    assert _review(world, request_id, "buyer").status_code == 409
    assert len(_reviews(world)) == 1


def test_history_sees_a_review_left_with_another_spelling(world):
    request_id = _completed(world)
    _review(world, request_id.upper(), "buyer")

    history = world.call("GET", "/swaps/history", "buyer").json()
    swap = next(s for s in history if s["id"] == request_id)
    assert swap["reviewed_by_me"] is True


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


@pytest.mark.parametrize("stars", [0, 6, -1, 2.5, "five", None, True, False, "4"])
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


# ---- reading reviews ------------------------------------------------------------------


def _stored_review(world, stars, created, rated="owner", rater="buyer", swap=None, text=None):
    from bson import ObjectId

    world.db["ratings"].docs.append(
        {
            "_id": ObjectId(),
            "swap_request_id": swap or f"swap-{len(world.db['ratings'].docs)}",
            "rater_user_id": rater,
            "rated_user_id": rated,
            "stars": stars,
            "text": text,
            "item_title": "Olive jacket",
            "created_at": created,
        }
    )


def test_a_profile_lists_reviews_newest_first_with_the_reviewer(world):
    from datetime import datetime

    _stored_review(world, 3, datetime(2026, 10, 1), text="ok")
    _stored_review(world, 5, datetime(2026, 12, 1), text="great", rater="third")
    _stored_review(world, 4, datetime(2026, 11, 1))

    res = world.call("GET", "/users/owner/reviews")

    assert res.status_code == 200
    reviews = res.json()
    assert [r["stars"] for r in reviews] == [5, 4, 3]
    assert reviews[0]["text"] == "great"
    assert reviews[0]["item_title"] == "Olive jacket"
    assert reviews[0]["reviewer"]["id"] == "third"
    assert reviews[0]["reviewer"]["username"]
    assert reviews[0]["created_at"].startswith("2026-12-01")


def test_a_profile_shows_at_most_the_10_most_recent(world):
    from datetime import datetime

    for day in range(1, 13):
        _stored_review(world, 5, datetime(2026, 12, day))

    reviews = world.call("GET", "/users/owner/reviews").json()
    assert len(reviews) == 10
    assert reviews[0]["created_at"].startswith("2026-12-12")
    assert len(world.call("GET", "/users/owner/reviews?limit=3").json()) == 3


@pytest.mark.parametrize("limit", [0, 51, -1])
def test_a_bad_limit_is_422(world, limit):
    assert world.call("GET", f"/users/owner/reviews?limit={limit}").status_code == 422


def test_a_profile_never_shows_old_pair_ratings_or_others_reviews(world):
    from datetime import datetime

    from bson import ObjectId

    world.db["ratings"].docs.append(
        {"_id": ObjectId(), "rater_user_id": "third", "rated_user_id": "owner", "stars": 1, "created_at": datetime(2026, 12, 5)}
    )
    _stored_review(world, 2, datetime(2026, 12, 2), rated="buyer")
    _stored_review(world, 5, datetime(2026, 12, 1))

    reviews = world.call("GET", "/users/owner/reviews").json()
    assert [r["stars"] for r in reviews] == [5]


def test_a_profile_with_no_reviews_lists_none(world):
    assert world.call("GET", "/users/owner/reviews").json() == []


def test_my_review_says_whether_i_reviewed_the_swap(world):
    request_id = _completed(world)
    path = f"/swaps/requests/{request_id}/my-review"

    assert world.call("GET", path, "buyer").json() == {"reviewed": False, "review": None}

    _review(world, request_id, "buyer", stars=4, text="Nice")

    mine = world.call("GET", path, "buyer").json()
    assert mine["reviewed"] is True
    assert mine["review"]["stars"] == 4 and mine["review"]["text"] == "Nice"
    assert world.call("GET", path, "owner").json()["reviewed"] is False


def test_my_review_is_only_for_the_two_people_in_the_swap(world):
    request_id = _completed(world)
    path = f"/swaps/requests/{request_id}/my-review"

    assert world.call("GET", path, "third").status_code == 403
    assert world.call("GET", path).status_code == 401


def test_my_review_of_an_unknown_swap_is_404(world):
    from bson import ObjectId

    assert world.call("GET", f"/swaps/requests/{ObjectId()}/my-review", "buyer").status_code == 404


def test_history_marks_which_completed_swaps_i_reviewed(world):
    request_id = _completed(world)

    def flag(user):
        history = world.call("GET", "/swaps/history", user).json()
        return next(s for s in history if s["id"] == request_id)["reviewed_by_me"]

    assert flag("buyer") is False and flag("owner") is False
    _review(world, request_id, "buyer")
    assert flag("buyer") is True and flag("owner") is False


def test_history_has_no_review_flag_on_swaps_that_didnt_complete(world):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    assert world.decline(request_id).status_code == 200

    history = world.call("GET", "/swaps/history", "buyer").json()
    swap = next(s for s in history if s["id"] == request_id)
    assert "reviewed_by_me" not in swap


# ---- asking the owner -------------------------------------------------------------------


def _notifications(world, event_type):
    return [c.kwargs for c in world.notify_mock.call_args_list if c.kwargs.get("event_type") == event_type]


def test_got_it_asks_the_owner_to_review_the_buyer(world):
    request_id = _completed(world)

    [prompt] = _notifications(world, "review_prompt")
    assert prompt["user_id"] == "owner"
    assert prompt["request_id"] == request_id
    assert prompt["message"].startswith("How was your swap with ")
    assert prompt["metadata"]["other_user_id"] == "buyer"
    assert prompt["metadata"]["item_title"] == "Olive jacket"


def test_only_got_it_asks_for_a_review(world):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    assert world.decline(request_id).status_code == 200
    assert _notifications(world, "review_prompt") == []


def test_a_second_got_it_doesnt_ask_again(world):
    request_id = _completed(world)
    assert world.confirm(request_id).status_code == 400
    assert len(_notifications(world, "review_prompt")) == 1


def test_a_failed_prompt_still_completes_the_swap(world):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200

    async def fail_prompt(**kwargs):
        if kwargs.get("event_type") == "review_prompt":
            raise RuntimeError("notifications down")
        return {"id": "n1"}

    world.notify_mock.side_effect = fail_prompt
    assert world.confirm(request_id).status_code == 200
    assert world.swap_doc(request_id)["status"] == "completed"


def test_the_prompt_is_still_sent_if_looking_up_the_buyer_fails(world):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200

    with patch("routes.swap_routes.get_user_by_id", AsyncMock(side_effect=RuntimeError("db down"))):
        assert world.confirm(request_id).status_code == 200

    [prompt] = _notifications(world, "review_prompt")
    assert prompt["message"] == "How was your swap with the buyer?"
