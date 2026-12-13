"""Sizes and size filter: the one-time migration of free-text item sizes."""

import asyncio
from datetime import datetime

import pytest
from bson import ObjectId

from config_defaults.sizes import OTHER_SIZE
from scripts.migrate_item_sizes import EVENT_TYPE, map_size, migrate, notification_text
from tests.fake_mongo import FakeDB


@pytest.mark.parametrize(
    "category,raw,expected",
    [
        ("Tops", "small", "S"),
        ("Tops", "s", "S"),
        ("Tops", " Small ", "S"),
        ("Dresses", "medium", "M"),
        ("Jackets", "Medium", "M"),
        ("Sweaters", "Large", "L"),
        ("Bottoms", "x-small", "XS"),
        ("Tops", "Extra Large", "XL"),
        ("Tops", "2XL", "XXL"),
        ("Tops", "M", "M"),
        ("tops", "m", "M"),
        ("Shoes", "38", "EU 38"),
        ("Shoes", "EU38", "EU 38"),
        ("Shoes", "eu 47", "EU 47"),
        ("Shoes", "38.5", OTHER_SIZE),
        ("Shoes", "8", OTHER_SIZE),
        ("Shoes", "48", OTHER_SIZE),
        ("Shoes", "M", OTHER_SIZE),
        ("Bottoms", "32", OTHER_SIZE),
        ("Tops", "8", OTHER_SIZE),
        ("Tops", "", OTHER_SIZE),
        ("Tops", None, OTHER_SIZE),
        ("Accessories", "OS", "One size"),
        ("Accessories", None, "One size"),
        ("Hats", "M", OTHER_SIZE),
        (None, "M", OTHER_SIZE),
    ],
)
def test_migration_maps_known_spellings(category, raw, expected):
    assert map_size(category, raw) == expected


def _migration_db():
    db = FakeDB()
    rows = [
        ("Tops", "Medium", "o1", "Linen shirt"),
        ("Shoes", "39", "o1", "Sneakers"),
        ("Bottoms", "32", "o2", "Jeans"),
        ("Bottoms", "W30", "o2", "Chinos"),
        ("Shoes", "9.5", "o3", "Boots"),
        ("Tops", "L", "o3", "Already fine"),
        ("Accessories", "One size", "o3", "Scarf"),
    ]
    for category, size, owner, title in rows:
        db["items"].docs.append(
            {"_id": ObjectId(), "title": title, "category": category, "size": size,
             "owner_id": owner, "status": "available"}
        )
    return db


def _by_title(db):
    return {d["title"]: d for d in db["items"].docs}


NOW = datetime(2026, 12, 12, 10, 0)


def test_migration_maps_sizes_and_sets_the_rest_to_other():
    db = _migration_db()
    summary = asyncio.run(migrate(db, now=NOW))
    items = _by_title(db)
    assert items["Linen shirt"]["size"] == "M"
    assert items["Sneakers"]["size"] == "EU 39"
    assert items["Jeans"]["size"] == OTHER_SIZE
    assert items["Chinos"]["size"] == OTHER_SIZE
    assert items["Boots"]["size"] == OTHER_SIZE
    assert items["Jeans"]["size_migrated_from"] == "32"
    assert items["Jeans"]["size_migrated"] is True
    assert "size_migrated" not in items["Already fine"]
    assert "size_migrated" not in items["Scarf"]
    assert summary["changed"] == 5
    assert len(summary["items"]) == 5


def test_migration_notifies_each_affected_owner_once():
    db = _migration_db()
    asyncio.run(migrate(db, now=NOW))
    notes = db["notifications"].docs
    assert sorted(n["user_id"] for n in notes) == ["o2", "o3"]
    by_owner = {n["user_id"]: n for n in notes}
    assert by_owner["o2"]["event_type"] == EVENT_TYPE
    assert by_owner["o2"]["message"] == (
        "Please update the size on Jeans and Chinos so buyers can find it."
    )
    assert by_owner["o3"]["message"] == "Please update the size on Boots so buyers can find it."
    assert len(by_owner["o2"]["item_ids"]) == 2
    assert by_owner["o2"]["read"] is False


def test_migration_second_run_changes_nothing():
    db = _migration_db()
    asyncio.run(migrate(db, now=NOW))
    snapshot = [dict(d) for d in db["items"].docs]
    notes = len(db["notifications"].docs)
    summary = asyncio.run(migrate(db, now=NOW))
    assert summary == {"items": [], "changed": 0, "notified": []}
    assert [dict(d) for d in db["items"].docs] == snapshot
    assert len(db["notifications"].docs) == notes


def test_migration_dry_run_changes_nothing_but_reports_everything():
    db = _migration_db()
    snapshot = [dict(d) for d in db["items"].docs]
    summary = asyncio.run(migrate(db, dry_run=True, now=NOW))
    assert [dict(d) for d in db["items"].docs] == snapshot
    assert db["notifications"].docs == []
    assert summary["changed"] == 0
    assert {(r["from"], r["to"]) for r in summary["items"]} == {
        ("Medium", "M"), ("39", "EU 39"), ("32", OTHER_SIZE), ("W30", OTHER_SIZE),
        ("9.5", OTHER_SIZE),
    }
    assert sorted(n["owner_id"] for n in summary["notified"]) == ["o2", "o3"]


def test_migration_does_not_overwrite_a_size_changed_meanwhile():
    db = _migration_db()
    items = db["items"]
    real_update = items.update_one

    async def racing_update(query, update, *args, **kwargs):
        if query.get("size") == "32":
            # The owner edits the jeans just before the script writes.
            jeans = next(d for d in items.docs if d["title"] == "Jeans")
            jeans["size"] = "L"
        return await real_update(query, update, *args, **kwargs)

    items.update_one = racing_update
    asyncio.run(migrate(db, now=NOW))
    jeans = _by_title(db)["Jeans"]
    assert jeans["size"] == "L"
    assert "size_migrated" not in jeans
    o2 = [n for n in db["notifications"].docs if n["user_id"] == "o2"]
    assert o2[0]["message"] == "Please update the size on Chinos so buyers can find it."


@pytest.mark.parametrize("error", [RuntimeError("database unavailable"), asyncio.CancelledError()])
def test_migration_recovers_when_stopped_before_writing_the_notice(error):
    db = _migration_db()
    notes = db["notifications"]
    real_write = notes.find_one_and_update
    calls = {"n": 0}

    async def failing_write(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise error
        return await real_write(*args, **kwargs)

    notes.find_one_and_update = failing_write
    with pytest.raises(type(error)):
        asyncio.run(migrate(db, now=NOW))
    asyncio.run(migrate(db, now=NOW))
    assert sorted(n["user_id"] for n in notes.docs) == ["o2", "o3"]


@pytest.mark.parametrize("error", [RuntimeError("database unavailable"), asyncio.CancelledError()])
def test_migration_recovers_when_stopped_after_the_notice_before_marking(error):
    """The notice is written, then the run stops before the items are marked.
    The next run reuses that notice: no owner is skipped, none notified twice."""
    db = _migration_db()
    items = db["items"]
    real_update = items.update_one
    stopped = {"done": False}

    async def stop_on_first_mark(query, update, *args, **kwargs):
        marking = "size_other_notified_at" in update.get("$set", {})
        if marking and not stopped["done"]:
            stopped["done"] = True
            raise error
        return await real_update(query, update, *args, **kwargs)

    items.update_one = stop_on_first_mark
    with pytest.raises(type(error)):
        asyncio.run(migrate(db, now=NOW))
    assert len(db["notifications"].docs) == 1  # written, items not yet marked
    asyncio.run(migrate(db, now=NOW))
    assert sorted(n["user_id"] for n in db["notifications"].docs) == ["o2", "o3"]
    pending = [d for d in items.docs if d["size"] == OTHER_SIZE]
    assert all("size_other_notified_at" in d for d in pending)
    asyncio.run(migrate(db, now=NOW))
    assert len(db["notifications"].docs) == 2


def test_migration_notifies_owner_whose_item_was_fixed_before_notice():
    db = _migration_db()
    asyncio.run(migrate(db, now=NOW))
    # A later run with a new unmappable item notifies only for that item.
    db["items"].docs.append(
        {"_id": ObjectId(), "title": "Belt", "category": "Belts", "size": "90",
         "owner_id": "o2", "status": "available"}
    )
    asyncio.run(migrate(db, now=NOW))
    o2 = [n["message"] for n in db["notifications"].docs if n["user_id"] == "o2"]
    assert o2[-1] == "Please update the size on Belt so buyers can find it."
    assert len(o2) == 2


def test_notification_text_names_every_item():
    assert notification_text(["A"]) == "Please update the size on A so buyers can find it."
    assert notification_text(["A", "B", "C"]) == (
        "Please update the size on A, B and C so buyers can find it."
    )
