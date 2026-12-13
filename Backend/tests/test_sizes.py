"""Sizes and size filter: fixed size lists, the listing check, the size filter
and saved sizes."""

import json
import re
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from bson import ObjectId

from config_defaults import sizes as size_config
from config_defaults.sizes import (
    CATEGORY_SIZE_GROUP,
    OTHER_SIZE,
    SIZE_GROUPS,
    USER_SIZE_KEYS,
    listing_size_error,
)
from services import auth_service
from tests.fake_mongo import FakeDB
from tests.swap_world import SwapWorld

CONSTANTS_JS = Path(__file__).resolve().parents[2] / "Frontend" / "src" / "config" / "constants.js"


@pytest.fixture
def world():
    with SwapWorld() as w:
        yield w


def _listing(**overrides):
    body = {
        "title": "Grey hoodie",
        "description": "Warm",
        "category": "Sweaters",
        "size": "M",
        "condition": "Good",
        "credits": 2.0,
    }
    body.update(overrides)
    return body


def _create(world, user="owner", **overrides):
    return world.call("POST", "/items/", user, json=_listing(**overrides))


def _seed_item(world, category, size, owner="third", **extra):
    oid = ObjectId()
    world.db["items"].docs.append(
        {
            "_id": oid,
            "title": f"{category} {size}",
            "category": category,
            "size": size,
            "credits": 1.0,
            "owner_id": owner,
            "status": "available",
            "images": [],
            **extra,
        }
    )
    return str(oid)


# ---- the lists ---------------------------------------------------------------


def _js_object(source, name):
    """Parse a plain `export const NAME = { ... };` literal from constants.js."""
    match = re.search(rf"export const {name} = (\{{.*?\n\}});", source, re.S)
    assert match, f"{name} not found in constants.js"
    literal = match.group(1)
    literal = re.sub(r"//[^\n]*", "", literal)
    literal = literal.replace("'", '"')
    literal = re.sub(r"(\w+):", r'"\1":', literal)
    literal = re.sub(r",(\s*[\]}])", r"\1", literal)
    return json.loads(literal)


def test_frontend_and_backend_size_lists_match():
    source = CONSTANTS_JS.read_text()
    assert _js_object(source, "SIZE_GROUPS") == SIZE_GROUPS
    assert _js_object(source, "CATEGORY_SIZE_GROUP") == CATEGORY_SIZE_GROUP
    assert re.search(r"USER_SIZE_KEYS = \['tops', 'bottoms', 'shoes'\]", source)
    assert tuple(USER_SIZE_KEYS) == ("tops", "bottoms", "shoes")
    assert f"OTHER_SIZE = '{OTHER_SIZE}'" in source


def test_size_lists_follow_the_prd():
    letters = ["XS", "S", "M", "L", "XL", "XXL"]
    assert SIZE_GROUPS["tops"] == letters
    assert SIZE_GROUPS["bottoms"] == letters
    assert SIZE_GROUPS["shoes"] == [f"EU {n}" for n in range(35, 48)]
    assert SIZE_GROUPS["accessories"] == ["One size"]
    for category in ("Tops", "Dresses", "Jackets", "Sweaters"):
        assert CATEGORY_SIZE_GROUP[category] == "tops"
    assert OTHER_SIZE not in size_config.ALL_SIZES


def test_listing_size_error_matches_category_case_insensitively():
    assert listing_size_error("tops", "M") is None
    assert listing_size_error("SHOES", "EU 40") is None
    assert listing_size_error("Shoes", "M") is not None
    assert listing_size_error("Tops", "EU 40") is not None
    assert listing_size_error("Tops", "m") is not None
    assert listing_size_error("Tops", OTHER_SIZE) is not None
    assert listing_size_error("Hats", "One size") is not None
    assert listing_size_error(None, "M") is not None


# ---- creating and editing listings -------------------------------------------


def test_new_listing_with_listed_size_is_created(world):
    res = _create(world, category="Shoes", size="EU 42")
    assert res.status_code == 201, res.text
    assert res.json()["size"] == "EU 42"


@pytest.mark.parametrize(
    "category,size",
    [
        ("Tops", "medium"),
        ("Tops", "EU 40"),
        ("Shoes", "42"),
        ("Shoes", "EU 48"),
        ("Bottoms", "32"),
        ("Accessories", "M"),
        ("Tops", OTHER_SIZE),
        ("Tops", None),
        ("Tops", ""),
        ("Hats", "One size"),
        (None, "M"),
    ],
)
def test_new_listing_with_size_outside_category_list_returns_422(world, category, size):
    before = len(world.db["items"].docs)
    res = _create(world, category=category, size=size)
    assert res.status_code == 422, res.text
    assert len(world.db["items"].docs) == before
    world.add_credits_mock.assert_not_awaited()


def test_new_listing_needs_login_before_size_check(world):
    res = world.call("POST", "/items/", None, json=_listing(size="nope"))
    assert res.status_code == 401


def test_edit_to_size_outside_category_returns_422(world):
    res = world.call("PATCH", f"/items/{world.item_id}", "owner", json={"size": "EU 40"})
    assert res.status_code == 422, res.text
    assert world.db["items"].docs[0]["size"] == "M"


def test_edit_category_without_matching_size_returns_422(world):
    res = world.call("PATCH", f"/items/{world.item_id}", "owner", json={"category": "Shoes"})
    assert res.status_code == 422, res.text
    assert world.db["items"].docs[0]["category"] == "tops"


def test_edit_category_and_size_together(world):
    res = world.call(
        "PATCH", f"/items/{world.item_id}", "owner", json={"category": "Shoes", "size": "EU 39"}
    )
    assert res.status_code == 200, res.text
    assert world.db["items"].docs[0]["size"] == "EU 39"


def test_owner_of_other_item_must_pick_a_listed_size(world):
    item_id = _seed_item(world, "Bottoms", OTHER_SIZE, owner="owner", size_migrated=True)
    keep = world.call(
        "PATCH", f"/items/{item_id}", "owner", json={"title": "Jeans", "size": OTHER_SIZE}
    )
    assert keep.status_code == 422, keep.text
    fixed = world.call("PATCH", f"/items/{item_id}", "owner", json={"title": "Jeans", "size": "L"})
    assert fixed.status_code == 200, fixed.text
    assert fixed.json()["size"] == "L"


def test_other_is_never_accepted_from_the_api(world):
    assert _create(world, size=OTHER_SIZE).status_code == 422
    res = world.call("PATCH", f"/items/{world.item_id}", "owner", json={"size": OTHER_SIZE})
    assert res.status_code == 422


@pytest.mark.parametrize(
    "patch_body",
    [{"title": "Jeans"}, {"description": "Blue"}, {"credits": 2.0}, {"keepImageIds": []}],
)
def test_any_listing_edit_on_an_other_item_must_pick_a_size(world, patch_body):
    item_id = _seed_item(world, "Bottoms", OTHER_SIZE, owner="owner", size_migrated=True)
    res = world.call("PATCH", f"/items/{item_id}", "owner", json=patch_body)
    assert res.status_code == 422, res.text
    stored = next(d for d in world.db["items"].docs if str(d["_id"]) == item_id)
    assert stored["size"] == OTHER_SIZE
    assert stored["title"] == f"Bottoms {OTHER_SIZE}"


def test_listing_edit_on_an_old_free_text_size_must_pick_a_size(world):
    item_id = _seed_item(world, "Tops", "Medium", owner="owner")
    assert world.call("PATCH", f"/items/{item_id}", "owner", json={"title": "Tee"}).status_code == 422
    res = world.call("PATCH", f"/items/{item_id}", "owner", json={"title": "Tee", "size": "M"})
    assert res.status_code == 200, res.text


def test_listing_edit_with_a_listed_size_still_works(world):
    res = world.call("PATCH", f"/items/{world.item_id}", "owner", json={"title": "New title"})
    assert res.status_code == 200, res.text


def test_status_only_edit_does_not_check_size(world):
    item_id = _seed_item(world, "Bottoms", OTHER_SIZE, owner="owner", size_migrated=True)
    res = world.call("PATCH", f"/items/{item_id}", "owner", json={"status": "available"})
    assert res.status_code == 200, res.text


def test_someone_else_cannot_change_the_size(world):
    res = world.call("PATCH", f"/items/{world.item_id}", "buyer", json={"size": "L"})
    assert res.status_code == 403
    assert world.db["items"].docs[0]["size"] == "M"


# ---- size filter -------------------------------------------------------------


def test_filtering_by_size_returns_only_matching_items(world):
    s_top = _seed_item(world, "Tops", "S")
    l_jacket = _seed_item(world, "Jackets", "L")
    shoes = _seed_item(world, "Shoes", "EU 42")
    res = world.call("GET", "/items/", "buyer", params={"size": "S"})
    assert res.status_code == 200, res.text
    assert {i["id"] for i in res.json()} == {s_top}
    assert l_jacket and shoes


def test_filtering_by_several_sizes(world):
    s_top = _seed_item(world, "Tops", "S")
    shoes = _seed_item(world, "Shoes", "EU 42")
    _seed_item(world, "Tops", "XL")
    res = world.call("GET", "/items/", "buyer", params=[("size", "S"), ("size", "EU 42")])
    assert res.status_code == 200, res.text
    assert {i["id"] for i in res.json()} == {s_top, shoes}


def test_no_size_filter_returns_everything(world):
    _seed_item(world, "Tops", "S")
    res = world.call("GET", "/items/", "buyer")
    assert len(res.json()) == 2


def test_size_filter_combines_with_other_filters(world):
    _seed_item(world, "Tops", "M", status="swapped")
    res = world.call("GET", "/items/", "buyer", params={"size": "M", "status": "available"})
    assert [i["id"] for i in res.json()] == [world.item_id]


def test_legacy_free_text_sizes_still_list(world):
    _seed_item(world, "Tops", "Medium")
    res = world.call("GET", "/items/", "buyer")
    assert res.status_code == 200
    assert "Medium" in {i["size"] for i in res.json()}


# ---- saved sizes ---------------------------------------------------------------


class UserWorld:
    """Real user routes against a FakeDB users collection."""

    def __init__(self):
        self.db = FakeDB()
        self.ids = {}
        for name in ("alice", "bob"):
            oid = ObjectId()
            self.ids[name] = str(oid)
            self.db["users"].docs.append(
                {
                    "_id": oid,
                    "email": f"{name}@example.com",
                    "username": name,
                    "full_name": name.title(),
                    "credits": 3.0,
                    "email_verified": True,
                }
            )

    def headers(self, name):
        return {"Authorization": f"Bearer {auth_service.create_access_token(self.ids[name])}"}

    def stored(self, name):
        return next(u for u in self.db["users"].docs if str(u["_id"]) == self.ids[name])


@pytest.fixture
def users():
    world = UserWorld()
    stats = AsyncMock(return_value={"average_rating": None, "total_ratings": 0})
    with patch("services.user_service.get_db", return_value=world.db), patch(
        "services.user_service._get_db_optional", return_value=world.db
    ), patch("services.rating_service.get_user_rating_stats", stats), patch(
        "services.swap_service.get_held_credits", AsyncMock(return_value=0.0)
    ):
        yield world


def test_save_my_sizes(client, users):
    res = client.patch(
        f"/users/{users.ids['alice']}",
        json={"sizes": {"tops": "M", "bottoms": "", "shoes": "EU 39"}},
        headers=users.headers("alice"),
    )
    assert res.status_code == 200, res.text
    expected = {"tops": "M", "bottoms": None, "shoes": "EU 39"}
    assert res.json()["sizes"] == expected
    assert users.stored("alice")["sizes"] == expected


def test_saved_sizes_can_be_partial_or_cleared(client, users):
    url = f"/users/{users.ids['alice']}"
    res = client.patch(url, json={"sizes": {"shoes": "EU 40"}}, headers=users.headers("alice"))
    assert res.json()["sizes"] == {"tops": None, "bottoms": None, "shoes": "EU 40"}
    res = client.patch(url, json={"sizes": {}}, headers=users.headers("alice"))
    assert res.status_code == 200, res.text
    assert users.stored("alice")["sizes"] == {"tops": None, "bottoms": None, "shoes": None}


@pytest.mark.parametrize(
    "sizes",
    [
        {"tops": "medium"},
        {"tops": "EU 40"},
        {"shoes": "M"},
        {"shoes": "42"},
        {"tops": OTHER_SIZE},
        {"accessories": "One size"},
        {"hats": "M"},
        "M",
        ["M"],
    ],
)
def test_invalid_saved_sizes_return_422(client, users, sizes):
    res = client.patch(
        f"/users/{users.ids['alice']}", json={"sizes": sizes}, headers=users.headers("alice")
    )
    assert res.status_code == 422, res.text
    assert "sizes" not in users.stored("alice")


def test_cannot_save_someone_elses_sizes(client, users):
    res = client.patch(
        f"/users/{users.ids['alice']}",
        json={"sizes": {"tops": "S"}},
        headers=users.headers("bob"),
    )
    assert res.status_code == 403
    assert "sizes" not in users.stored("alice")


def test_saving_sizes_needs_login(client, users):
    res = client.patch(f"/users/{users.ids['alice']}", json={"sizes": {"tops": "S"}})
    assert res.status_code == 401


def test_saved_sizes_only_shown_to_their_owner(client, users):
    users.stored("alice")["sizes"] = {"tops": "M", "bottoms": None, "shoes": None}
    own = client.get(f"/users/{users.ids['alice']}", headers=users.headers("alice"))
    other = client.get(f"/users/{users.ids['alice']}", headers=users.headers("bob"))
    anonymous = client.get(f"/users/{users.ids['alice']}")
    assert own.json()["sizes"] == {"tops": "M", "bottoms": None, "shoes": None}
    assert other.json()["sizes"] is None
    assert anonymous.json()["sizes"] is None


def test_me_returns_saved_sizes(client, users):
    users.stored("alice")["sizes"] = {"tops": "L", "bottoms": "M", "shoes": "EU 44"}
    res = client.get("/auth/me", headers=users.headers("alice"))
    assert res.status_code == 200, res.text
    assert res.json()["sizes"] == {"tops": "L", "bottoms": "M", "shoes": "EU 44"}
