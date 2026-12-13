"""The one-time backfill of owner_id on old swap requests."""

import asyncio
import copy

import pytest

from bson import ObjectId

from scripts.backfill_swap_owner_id import backfill
from tests.fake_mongo import FakeDB


def _seed():
    db = FakeDB()
    items = {name: ObjectId() for name in ("jacket", "scarf", "ownerless", "self")}
    db["items"].docs.extend(
        [
            {"_id": items["jacket"], "title": "Jacket", "owner_id": "o1", "status": "swapped"},
            {"_id": items["scarf"], "title": "Scarf", "owner_id": "o2", "status": "available"},
            {"_id": items["ownerless"], "title": "Hat", "status": "available"},
            {"_id": items["self"], "title": "Boots", "owner_id": "b4", "status": "available"},
        ]
    )
    db["swap_requests"].docs.extend(
        [
            # owner_id missing -> set from the item.
            {"_id": 1, "status": "completed", "item_id": str(items["jacket"]), "requester_id": "b1"},
            # owner_id stored as null -> set from the item.
            {"_id": 2, "status": "cancelled", "item_id": str(items["scarf"]),
             "requester_id": "b2", "owner_id": None},
            # Already has an owner -> never touched, even if the item disagrees.
            {"_id": 3, "status": "completed", "item_id": str(items["jacket"]),
             "requester_id": "b3", "owner_id": "someone-else"},
            # Item deleted -> skipped.
            {"_id": 4, "status": "completed", "item_id": str(ObjectId()), "requester_id": "b1"},
            # Item without an owner -> skipped.
            {"_id": 5, "status": "completed", "item_id": str(items["ownerless"]), "requester_id": "b1"},
            # Item owner is the buyer -> skipped.
            {"_id": 6, "status": "completed", "item_id": str(items["self"]), "requester_id": "b4"},
            # No item id at all -> skipped.
            {"_id": 7, "status": "rejected", "requester_id": "b1"},
        ]
    )
    return db


def _owners(db):
    return {d["_id"]: d.get("owner_id", "<missing>") for d in db["swap_requests"].docs}


def test_dry_run_lists_the_changes_and_changes_nothing():
    db = _seed()
    before = copy.deepcopy(db["swap_requests"].docs)

    summary = asyncio.run(backfill(db, dry_run=True))

    assert db["swap_requests"].docs == before
    assert summary["found"] == 6
    assert summary["changed"] == 0
    assert [(r["id"], r["owner_id"]) for r in summary["requests"]] == [("1", "o1"), ("2", "o2")]
    assert {r["id"]: r["reason"] for r in summary["skipped"]} == {
        "4": "item not found",
        "5": "item has no owner",
        "6": "item owner is the buyer",
        "7": "item not found",
    }


def test_apply_sets_the_owner_from_the_item():
    db = _seed()

    summary = asyncio.run(backfill(db))

    assert summary["changed"] == 2
    assert _owners(db) == {
        1: "o1",
        2: "o2",
        3: "someone-else",
        4: "<missing>",
        5: "<missing>",
        6: "<missing>",
        7: "<missing>",
    }


def test_only_owner_id_changes():
    db = _seed()
    before = {d["_id"]: copy.deepcopy(d) for d in db["swap_requests"].docs}
    items_before = copy.deepcopy(db["items"].docs)

    asyncio.run(backfill(db))

    for doc in db["swap_requests"].docs:
        old = {k: v for k, v in before[doc["_id"]].items() if k != "owner_id"}
        assert {k: v for k, v in doc.items() if k != "owner_id"} == old
    assert db["items"].docs == items_before
    assert db["transactions"].docs == [] and db["users"].docs == []


def test_running_twice_changes_nothing_the_second_time():
    db = _seed()
    asyncio.run(backfill(db))
    after_first = copy.deepcopy(db["swap_requests"].docs)

    summary = asyncio.run(backfill(db))

    assert summary["changed"] == 0
    assert summary["requests"] == []
    assert len(summary["skipped"]) == 4
    assert db["swap_requests"].docs == after_first


def test_an_owner_set_between_reading_and_writing_is_kept():
    """The write is guarded on owner_id still being empty."""
    db = _seed()
    real_update = db["swap_requests"].update_one

    async def update_after_someone_else(query, update, *a, **kw):
        for d in db["swap_requests"].docs:
            if d["_id"] == query["_id"]:
                d["owner_id"] = "set-meanwhile"
        return await real_update(query, update, *a, **kw)

    db["swap_requests"].update_one = update_after_someone_else
    summary = asyncio.run(backfill(db))

    assert summary["changed"] == 0
    assert _owners(db)[1] == "set-meanwhile" and _owners(db)[2] == "set-meanwhile"


def test_a_backfilled_swap_counts_on_the_owners_profile():
    from unittest.mock import patch

    from services import swap_service

    db = _seed()
    with patch("services.swap_service._get_db_optional", return_value=db):
        assert asyncio.run(swap_service.count_completed_swaps("o1")) == 0
        asyncio.run(backfill(db))
        assert asyncio.run(swap_service.count_completed_swaps("o1")) == 1
        assert asyncio.run(swap_service.count_completed_swaps("b1")) == 3


_MISSING = object()


def _one(item_owner, requester="buyer"):
    db = FakeDB()
    item_id = ObjectId()
    item = {"_id": item_id, "title": "Odd"}
    if item_owner is not _MISSING:
        item["owner_id"] = item_owner
    db["items"].docs.append(item)
    db["swap_requests"].docs.append(
        {"_id": 1, "status": "completed", "item_id": str(item_id), "requester_id": requester}
    )
    return db


@pytest.mark.parametrize("owner", [["o1", "o2"], {"id": "o1"}, 42, "   ", ""])
def test_a_malformed_item_owner_is_skipped_not_copied(owner):
    db = _one(owner)

    summary = asyncio.run(backfill(db))

    assert summary["changed"] == 0
    assert "owner_id" not in db["swap_requests"].docs[0]
    assert summary["skipped"][0]["reason"] in ("item has no owner", "item owner is not a valid id")


def test_the_owner_and_buyer_are_compared_as_ids_not_as_text():
    oid = "abcdefabcdefabcdefabcdef"
    db = _one(oid, requester=oid.upper())

    summary = asyncio.run(backfill(db))

    assert summary["changed"] == 0
    assert summary["skipped"][0]["reason"] == "item owner is the buyer"


def test_an_objectid_owner_is_saved_in_its_stored_form():
    """Profiles look owners up by the canonical (lowercase) id."""
    oid = "abcdefabcdefabcdefabcdef"
    db = _one(oid.upper())

    summary = asyncio.run(backfill(db, dry_run=True))
    assert summary["requests"][0]["owner_id"] == oid

    asyncio.run(backfill(db))
    assert db["swap_requests"].docs[0]["owner_id"] == oid


def test_a_plain_text_owner_id_is_kept_as_written():
    db = _one("Owner-7")

    asyncio.run(backfill(db))

    assert db["swap_requests"].docs[0]["owner_id"] == "Owner-7"


def test_a_backfilled_owner_sees_the_swap_on_their_profile():
    from unittest.mock import patch

    from services import swap_service

    oid = "abcdefabcdefabcdefabcdef"
    db = _one(oid.upper())
    asyncio.run(backfill(db))
    with patch("services.swap_service._get_db_optional", return_value=db):
        assert asyncio.run(swap_service.count_completed_swaps(oid)) == 1
        assert len(asyncio.run(swap_service.get_completed_swaps(oid))) == 1
