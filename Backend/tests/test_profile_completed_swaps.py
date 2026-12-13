"""Completed swaps on profiles: the count on the profile and the recent list."""

import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest
from bson import ObjectId

from services import swap_service
from tests.swap_world import SwapWorld

OTHER_STATES = [
    "pending",
    "approved",
    "rejected",
    "cancelled",
    "declined_at_pickup",
    "expired",
]


@pytest.fixture
def world():
    with SwapWorld(item_credits=3.0) as w:
        # Usernames equal ids in SwapWorld.
        with patch("services.user_service.get_user_by_username", AsyncMock(side_effect=w._user)):
            yield w


def _completed(world):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    assert world.confirm(request_id).status_code == 200
    return request_id


def _add_item(world, title, images=None, owner="owner"):
    oid = ObjectId()
    world.db["items"].docs.append(
        {"_id": oid, "title": title, "owner_id": owner, "status": "swapped", "images": images or []}
    )
    return str(oid)


def _stored_swap(world, status="completed", owner="owner", buyer="buyer", item_id=None, **fields):
    oid = ObjectId()
    doc = {
        "_id": oid,
        "item_id": item_id or world.item_id,
        "requester_id": buyer,
        "owner_id": owner,
        "status": status,
        "credits_required": 3.0,
        **fields,
    }
    world.db["swap_requests"].docs.append(doc)
    return str(oid)


def _profile(world, user, viewer=None):
    return world.call("GET", f"/users/{user}", viewer).json()


def _history(world, user, **params):
    return world.call("GET", f"/users/{user}/swap-history", params=params)


# ---- the count ---------------------------------------------------------------------


def test_someone_with_no_swaps_has_a_count_of_zero(world):
    assert _profile(world, "third")["completed_swaps"] == 0


def test_a_completed_swap_counts_for_the_owner_and_the_buyer(world):
    _completed(world)

    assert _profile(world, "owner")["completed_swaps"] == 1
    assert _profile(world, "buyer")["completed_swaps"] == 1
    assert _profile(world, "third")["completed_swaps"] == 0


def test_the_count_is_the_same_by_username(world):
    _completed(world)

    res = world.call("GET", "/users/username/owner")

    assert res.status_code == 200
    assert res.json()["completed_swaps"] == 1


def test_the_count_is_public_like_the_rest_of_the_profile(world):
    _completed(world)

    assert _profile(world, "owner", viewer=None)["completed_swaps"] == 1
    assert _profile(world, "owner", viewer="third")["completed_swaps"] == 1


@pytest.mark.parametrize("status", OTHER_STATES)
def test_swaps_in_any_other_state_are_not_counted(world, status):
    _stored_swap(world, status=status)

    assert _profile(world, "owner")["completed_swaps"] == 0
    assert _profile(world, "buyer")["completed_swaps"] == 0


def test_the_count_matches_the_completed_records_on_both_sides(world):
    for _ in range(3):
        _stored_swap(world, owner="owner", buyer="buyer")
    for _ in range(2):
        _stored_swap(world, owner="buyer", buyer="owner")
    _stored_swap(world, owner="third", buyer="buyer")
    for status in OTHER_STATES:
        _stored_swap(world, status=status)

    assert _profile(world, "owner")["completed_swaps"] == 5
    assert _profile(world, "buyer")["completed_swaps"] == 6
    assert _profile(world, "third")["completed_swaps"] == 1


def test_a_swap_still_waiting_for_got_it_is_not_counted_until_it_completes(world):
    request_id = world.request_swap()
    world.approve(request_id)
    assert _profile(world, "owner")["completed_swaps"] == 0

    world.confirm(request_id)
    assert _profile(world, "owner")["completed_swaps"] == 1


def test_a_swap_declined_at_pickup_is_not_counted(world):
    request_id = world.request_swap()
    world.approve(request_id)
    assert world.decline(request_id).status_code == 200

    assert _profile(world, "owner")["completed_swaps"] == 0
    assert _profile(world, "buyer")["completed_swaps"] == 0


def test_new_requests_store_the_owner(world):
    request_id = world.request_swap()

    assert world.swap_doc(request_id)["owner_id"] == "owner"


def test_an_old_request_without_an_owner_counts_only_for_the_buyer(world):
    """Older requests have owner_id missing or null until the backfill runs."""
    _stored_swap(world, owner=None)

    assert _profile(world, "buyer")["completed_swaps"] == 1
    assert _profile(world, "owner")["completed_swaps"] == 0


def test_the_indexes_cover_both_sides(world):
    asyncio.run(swap_service.ensure_swap_indexes())

    keys = [keys for keys, _ in world.db["swap_requests"].indexes]
    assert [("status", 1), ("requester_id", 1)] in keys
    assert [("status", 1), ("owner_id", 1)] in keys


# ---- the recent list ------------------------------------------------------------------


def test_the_list_says_what_each_person_gave_or_got(world):
    request_id = _completed(world)
    world.db["items"].docs[0]["images"] = [{"id": "i1", "url": "/static/images/jacket.jpg"}]

    gave = _history(world, "owner").json()
    got = _history(world, "buyer").json()

    assert len(gave) == 1 and len(got) == 1
    assert gave[0]["id"] == request_id and gave[0]["role"] == "gave"
    assert got[0]["role"] == "got"
    for entry in (gave[0], got[0]):
        assert entry["item_id"] == world.item_id
        assert entry["item_title"] == "Olive jacket"
        assert entry["item_image_url"] == "/static/images/jacket.jpg"
        assert entry["completed_at"].startswith(str(datetime.now().year))


def test_the_list_never_names_the_other_person(world):
    _completed(world)

    entry = _history(world, "owner").json()[0]

    assert set(entry) == {"id", "item_id", "item_title", "item_image_url", "role", "completed_at"}
    assert "buyer" not in entry.values()


def test_the_list_is_newest_first(world):
    old = _stored_swap(world, completed_at="2026-09-01T10:00:00")
    new = _stored_swap(world, completed_at="2026-11-20T10:00:00")
    middle = _stored_swap(world, completed_at="2026-10-05T10:00:00")

    ids = [e["id"] for e in _history(world, "owner").json()]

    assert ids == [new, middle, old]


def test_older_swaps_with_a_datetime_or_no_completed_at_still_sort(world):
    a = _stored_swap(world, completed_at=datetime(2026, 8, 1, 9, 0))
    b = _stored_swap(world, completed_at=None, updated_at="2026-10-01T09:00:00")
    c = _stored_swap(world, completed_at="2026-09-01T09:00:00")

    entries = _history(world, "owner").json()

    assert [e["id"] for e in entries] == [b, c, a]
    assert entries[2]["completed_at"].startswith("2026-08-01T09:00:00")
    assert entries[0]["completed_at"] == "2026-10-01T09:00:00"


def test_the_list_shows_at_most_the_10_most_recent(world):
    ids = [_stored_swap(world, completed_at=f"2026-10-{day:02d}T10:00:00") for day in range(1, 13)]

    entries = _history(world, "owner").json()

    assert [e["id"] for e in entries] == list(reversed(ids))[:10]


def test_a_smaller_limit_is_honoured(world):
    for day in range(1, 5):
        _stored_swap(world, completed_at=f"2026-10-{day:02d}T10:00:00")

    assert len(_history(world, "owner", limit=2).json()) == 2


@pytest.mark.parametrize("limit", [0, 51, -1, "ten"])
def test_a_bad_limit_is_422(world, limit):
    assert _history(world, "owner", limit=limit).status_code == 422


@pytest.mark.parametrize("status", OTHER_STATES)
def test_the_list_shows_only_completed_swaps(world, status):
    _stored_swap(world, status=status)

    assert _history(world, "owner").json() == []
    assert _history(world, "buyer").json() == []


def test_the_list_has_each_persons_own_swaps_only(world):
    mine = _stored_swap(world, owner="owner", buyer="buyer")
    _stored_swap(world, owner="third", buyer="buyer")

    assert [e["id"] for e in _history(world, "owner").json()] == [mine]
    assert len(_history(world, "buyer").json()) == 2
    assert len(_history(world, "third").json()) == 1


def test_a_deleted_item_still_lists_without_a_title_or_photo(world):
    _stored_swap(world, item_id=str(ObjectId()), completed_at="2026-10-01T10:00:00")

    entry = _history(world, "owner").json()[0]

    assert entry["item_title"] is None and entry["item_image_url"] is None
    assert entry["role"] == "gave"


def test_each_entry_shows_its_own_item(world):
    shoes = _add_item(world, "Canvas shoes", images=[{"id": "s", "url": "/static/images/shoes.jpg"}])
    _stored_swap(world, item_id=shoes, completed_at="2026-11-01T10:00:00")
    _stored_swap(world, completed_at="2026-10-01T10:00:00")

    entries = _history(world, "owner").json()

    assert [e["item_title"] for e in entries] == ["Canvas shoes", "Olive jacket"]
    assert entries[0]["item_image_url"] == "/static/images/shoes.jpg"
    assert entries[1]["item_image_url"] is None


def test_someone_with_no_swaps_has_an_empty_list(world):
    res = _history(world, "third")

    assert res.status_code == 200 and res.json() == []


def test_the_list_needs_no_login(world):
    _completed(world)

    assert world.call("GET", "/users/owner/swap-history").status_code == 200


# ---- however the id is written --------------------------------------------------------


def test_the_count_is_the_same_whatever_case_the_id_is_written_in(world):
    """An ObjectId-style id resolves in any case; the count follows it."""
    canonical = "abcdefabcdefabcdefabcdef"
    _stored_swap(world, owner=canonical)
    _stored_swap(world, owner="third", buyer=canonical)
    person = {**world.users["owner"], "id": canonical}

    with patch("services.user_service.get_user_by_id", AsyncMock(return_value=person)):
        lower = world.call("GET", f"/users/{canonical}").json()
        upper = world.call("GET", f"/users/{canonical.upper()}").json()

    assert lower["completed_swaps"] == upper["completed_swaps"] == 2


def test_the_list_is_the_same_whatever_case_the_id_is_written_in(world):
    canonical = "abcdefabcdefabcdefabcdef"
    gave = _stored_swap(world, owner=canonical, completed_at="2026-11-01T10:00:00")
    got = _stored_swap(world, owner="third", buyer=canonical, completed_at="2026-10-01T10:00:00")

    entries = _history(world, canonical.upper()).json()

    assert [(e["id"], e["role"]) for e in entries] == [(gave, "gave"), (got, "got")]


# ---- timestamps with offsets ------------------------------------------------------------


def test_the_list_sorts_by_the_actual_moment_not_the_text(world):
    older = _stored_swap(world, completed_at="2027-01-02T10:00:00+02:00")  # 08:00 UTC
    newer = _stored_swap(world, completed_at="2027-01-02T09:00:00+00:00")
    newest = _stored_swap(world, completed_at="2027-01-02T09:30:00Z")

    entries = _history(world, "owner").json()

    assert [e["id"] for e in entries] == [newest, newer, older]
    # The timestamp is returned as stored, so the month reads as written.
    assert entries[2]["completed_at"] == "2027-01-02T10:00:00+02:00"


def test_an_unreadable_timestamp_sorts_last_without_breaking_the_list(world):
    good = _stored_swap(world, completed_at="2026-10-01T10:00:00")
    bad = _stored_swap(world, completed_at="sometime")

    assert [e["id"] for e in _history(world, "owner").json()] == [good, bad]
