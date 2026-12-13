"""New-member profile details: email verified, join date and items listed on
the profile, and nothing private shown to other people."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from bson import ObjectId

from tests.swap_world import SwapWorld


@pytest.fixture
def world():
    with SwapWorld(item_credits=3.0) as w:
        # Usernames equal ids in SwapWorld.
        with patch("services.user_service.get_user_by_username", AsyncMock(side_effect=w._user)), patch(
            "routes.user_routes.get_authenticated_user_id", side_effect=SwapWorld._auth
        ):
            yield w


def _by_id(world, user, viewer=None):
    res = world.call("GET", f"/users/{user}", viewer)
    assert res.status_code == 200, res.text
    return res.json()


def _by_username(world, user, viewer=None):
    res = world.call("GET", f"/users/username/{user}", viewer)
    assert res.status_code == 200, res.text
    return res.json()


BOTH = [_by_id, _by_username]


def _add_item(world, owner="owner", status="available"):
    oid = ObjectId()
    world.db["items"].docs.append({"_id": oid, "title": "Thing", "owner_id": owner, "status": status})
    return oid


# ---- email verified -------------------------------------------------------------------------


@pytest.mark.parametrize("get", BOTH)
def test_a_verified_email_is_on_the_profile(world, get):
    assert get(world, "owner", "buyer")["email_verified"] is True


@pytest.mark.parametrize("get", BOTH)
def test_an_unverified_or_missing_flag_reads_false(world, get):
    world.users["owner"]["email_verified"] = False
    assert get(world, "owner")["email_verified"] is False
    world.users["owner"].pop("email_verified")
    assert get(world, "owner")["email_verified"] is False


@pytest.mark.parametrize("get", BOTH)
def test_no_field_claims_student_status(world, get):
    world.users["owner"]["university"] = "Minerva"
    world.users["owner"]["campus"] = "Berlin"
    profile = get(world, "owner", "buyer")
    for key in profile:
        assert "student" not in key.lower()
        assert not ("verified" in key.lower() and key != "email_verified")


# ---- joined -----------------------------------------------------------------------------------


@pytest.mark.parametrize("get", BOTH)
def test_joined_comes_from_created_at(world, get):
    world.users["owner"]["created_at"] = datetime(2027, 1, 15, 9, 30, tzinfo=timezone.utc)
    assert get(world, "owner")["joined_at"].startswith("2027-01-15T09:30")


@pytest.mark.parametrize("get", BOTH)
def test_a_created_at_stored_as_text_is_returned_as_written(world, get):
    world.users["owner"]["created_at"] = "2026-11-03T12:00:00"
    assert get(world, "owner")["joined_at"] == "2026-11-03T12:00:00"


@pytest.mark.parametrize("get", BOTH)
def test_no_created_at_means_no_join_date_and_no_error(world, get):
    world.users["owner"].pop("created_at", None)
    assert get(world, "owner")["joined_at"] is None


@pytest.mark.parametrize("get", BOTH)
@pytest.mark.parametrize("bad", ["", "not a date", 12345, None, ["2026-01-01"], {"$date": 1}])
def test_an_unreadable_created_at_means_no_join_date(world, get, bad):
    world.users["owner"]["created_at"] = bad
    assert get(world, "owner")["joined_at"] is None


# ---- items listed ---------------------------------------------------------------------------


@pytest.mark.parametrize("get", BOTH)
def test_items_listed_counts_every_item_the_person_has(world, get):
    # SwapWorld already gives the owner one available item.
    _add_item(world, status="swapped")
    _add_item(world, status="reserved")
    _add_item(world, owner="buyer")
    assert get(world, "owner")["items_listed"] == 3
    assert get(world, "buyer")["items_listed"] == 1
    assert get(world, "third")["items_listed"] == 0


@pytest.mark.parametrize("get", BOTH)
def test_a_deleted_item_no_longer_counts(world, get):
    oid = _add_item(world)
    assert get(world, "owner")["items_listed"] == 2
    world.db["items"].docs[:] = [d for d in world.db["items"].docs if d["_id"] != oid]
    assert get(world, "owner")["items_listed"] == 1


def test_items_listed_matches_the_profile_listings(world):
    _add_item(world, status="swapped")
    listings = world.call("GET", "/items", params={"owner_id": "owner"}).json()
    assert _by_id(world, "owner")["items_listed"] == len(listings)


def _person(world, user_id, credits=0.0):
    """A user the real lookup would find by an ObjectId-style id in any case."""
    return {**world.users["owner"], "id": user_id, "username": user_id, "credits": credits}


def test_items_listed_uses_the_stored_id_whatever_the_case(world):
    owner = str(ObjectId())
    _add_item(world, owner=owner)
    _add_item(world, owner=owner)
    with patch("services.user_service.get_user_by_id", AsyncMock(return_value=_person(world, owner))):
        assert _by_id(world, owner.upper())["items_listed"] == 2


# ---- new member (the completed-swaps count decides) -----------------------------------------


@pytest.mark.parametrize("get", BOTH)
def test_new_until_the_first_completed_swap(world, get):
    assert get(world, "owner")["completed_swaps"] == 0
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    assert get(world, "owner")["completed_swaps"] == 0
    assert world.confirm(request_id).status_code == 200
    assert get(world, "owner")["completed_swaps"] == 1
    assert get(world, "buyer")["completed_swaps"] == 1


# ---- nothing private for other people ---------------------------------------------------------


PRIVATE = {"email": None, "credits": 0.0, "favorites": [], "sizes": None}


@pytest.mark.parametrize("get", BOTH)
@pytest.mark.parametrize("viewer", [None, "buyer"])
def test_other_people_see_nothing_private(world, get, viewer):
    world.users["owner"].update(
        favorites=["item_a"], sizes={"tops": "M"}, password_hash="x", salt="y",
        email_verification_token="t", applied_credit_refs=["r"], held_credits=2.0,
    )
    profile = get(world, "owner", viewer)
    for field, hidden in PRIVATE.items():
        assert profile[field] == hidden, field
    for field in ("password_hash", "salt", "email_verification_token", "applied_credit_refs", "held_credits"):
        assert field not in profile


@pytest.mark.parametrize("get", BOTH)
def test_you_see_your_own_private_details(world, get):
    world.users["owner"].update(favorites=["item_a"], sizes={"tops": "M"})
    profile = get(world, "owner", "owner")
    assert profile["email"] == "owner@example.com"
    assert profile["credits"] == 10.0
    assert profile["favorites"] == ["item_a"]
    assert profile["sizes"] == {"tops": "M"}


def test_you_are_yourself_whatever_the_case_of_your_id(world):
    owner = str(ObjectId())
    with patch("services.user_service.get_user_by_id", AsyncMock(return_value=_person(world, owner, 4.0))):
        assert _by_id(world, owner.upper(), owner)["credits"] == 4.0
        assert _by_id(world, owner, owner.upper())["credits"] == 4.0
        assert _by_id(world, owner, "buyer")["credits"] == 0.0


@pytest.mark.parametrize("get", BOTH)
def test_the_new_details_are_public(world, get):
    world.users["owner"]["created_at"] = "2026-11-03T12:00:00"
    profile = get(world, "owner")
    assert profile["email_verified"] is True
    assert profile["joined_at"] == "2026-11-03T12:00:00"
    assert profile["items_listed"] == 1
    assert profile["completed_swaps"] == 0


@pytest.mark.parametrize("get", BOTH)
def test_an_unknown_person_is_404(world, get):
    path = "/users/nobody" if get is _by_id else "/users/username/nobody"
    assert world.call("GET", path).status_code == 404


# ---- the join date is recorded for new accounts ---------------------------------------------


def test_a_new_account_records_when_it_was_created():
    import asyncio

    from services import user_service
    from tests.fake_mongo import FakeDB

    db = FakeDB()
    before = datetime.now(timezone.utc)
    with patch("services.user_service.get_db", return_value=db):
        user = asyncio.run(user_service.create_user("new@example.com", "newbie", "New Person", "s", "h"))
    after = datetime.now(timezone.utc)

    stored = db["users"].docs[0]
    assert before <= stored["created_at"] <= after
    assert stored["created_at"].tzinfo is not None
    assert user["created_at"] == stored["created_at"]


def test_a_new_accounts_profile_shows_its_join_date(world):
    world.users["owner"]["created_at"] = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)
    assert _by_username(world, "owner")["joined_at"].startswith("2026-12-12T10:00")


# ---- no raw account records -------------------------------------------------------------------


def test_no_route_returns_raw_account_records(world):
    """No profile or list route returns the stored account document."""
    world.users["owner"].update(password_hash="synthetic-hash", salt="s", email_verification_hash="h")
    world.db["users"].docs.append(
        {"_id": ObjectId(), "username": "synthetic", "password_hash": "synthetic-hash", "salt": "s"}
    )
    with patch("services.user_service.get_db", return_value=world.db):
        for path in ("/users/", "/users", "/users/owner", "/users/username/owner"):
            res = world.call("GET", path, follow_redirects=True)
            assert "synthetic-hash" not in res.text, path
            assert "password_hash" not in res.text, path


def test_a_join_date_with_spaces_comes_back_trimmed(world):
    world.users["owner"]["created_at"] = " 2026-12-01T10:00:00+00:00 "
    assert _by_id(world, "owner")["joined_at"] == "2026-12-01T10:00:00+00:00"
    assert _by_username(world, "owner")["joined_at"] == "2026-12-01T10:00:00+00:00"


def test_a_z_suffix_join_date_is_kept(world):
    world.users["owner"]["created_at"] = "2026-12-01T10:00:00Z"
    assert _by_id(world, "owner")["joined_at"] == "2026-12-01T10:00:00Z"


def test_reading_profiles_moves_no_credits(world):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    balances, swap = dict(world.balances), dict(world.swap_doc(request_id))
    for _ in range(2):
        _by_id(world, "owner")
        _by_username(world, "buyer", "owner")
    assert world.balances == balances
    assert world.swap_doc(request_id) == swap
