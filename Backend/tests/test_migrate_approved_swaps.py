"""The one-time Credit hold migration: old approved swaps become completed."""

import asyncio

from bson import ObjectId

from scripts.migrate_approved_swaps_to_completed import OLD_PAYOUT_PREFIX, migrate
from tests.fake_mongo import FakeDB


def _seed():
    db = FakeDB()
    items = {name: ObjectId() for name in ("swapped", "pending", "relisted", "paid_relisted")}
    db["items"].docs.extend(
        [
            {"_id": items["swapped"], "title": "Jacket", "owner_id": "o1", "status": "swapped"},
            {"_id": items["pending"], "title": "Scarf", "owner_id": "o2", "status": "pending"},
            {"_id": items["relisted"], "title": "Boots", "owner_id": "o3", "status": "available"},
            {"_id": items["paid_relisted"], "title": "Hat", "owner_id": "o4", "status": "available"},
        ]
    )
    db["transactions"].docs.append(
        {"user_id": "o4", "type": "swap_credit", "amount": 1.0, "description": OLD_PAYOUT_PREFIX + "Hat"}
    )
    db["swap_requests"].docs.extend(
        [
            # Legacy approval, item swapped: already paid -> migrate.
            {"_id": 1, "status": "approved", "item_id": str(items["swapped"]),
             "updated_at": "2026-11-01T10:00:00", "created_at": "2026-10-30T09:00:00"},
            # New-style approval (has approved_at): waiting for pickup -> keep.
            {"_id": 2, "status": "approved", "item_id": str(items["pending"]),
             "approved_at": "2026-12-11T10:00:00", "updated_at": "2026-12-11T10:00:00"},
            # Legacy-looking but no sign of payment -> skip, needs a manual check.
            {"_id": 3, "status": "approved", "item_id": str(items["relisted"]),
             "updated_at": "2026-11-02T10:00:00"},
            # Legacy, item relisted but the old payout is on record -> migrate.
            {"_id": 4, "status": "approved", "item_id": str(items["paid_relisted"]),
             "created_at": "2026-10-31T09:00:00"},
            # Other statuses are never touched.
            {"_id": 5, "status": "pending", "item_id": str(items["swapped"]),
             "updated_at": "2026-11-02T10:00:00"},
        ]
    )
    return db


def _statuses(db):
    return {d["_id"]: d["status"] for d in db["swap_requests"].docs}


def test_dry_run_reports_and_changes_nothing():
    db = _seed()
    before = [dict(d) for d in db["swap_requests"].docs]

    dry = asyncio.run(migrate(db, dry_run=True))

    assert dry["found"] == 3  # 1, 3, 4: approved without approved_at
    assert [r["id"] for r in dry["requests"]] == ["1", "4"]
    assert [(r["id"], r["reason"]) for r in dry["skipped"]] == [("3", "no evidence the owner was paid")]
    assert dry["migrated"] == 0
    assert db["swap_requests"].docs == before


def test_migrates_only_paid_legacy_approvals_and_is_idempotent():
    db = _seed()

    first = asyncio.run(migrate(db))

    assert first["migrated"] == 2
    assert _statuses(db) == {1: "completed", 2: "approved", 3: "approved", 4: "completed", 5: "pending"}
    docs = {d["_id"]: d for d in db["swap_requests"].docs}
    assert docs[1]["completed_at"] == "2026-11-01T10:00:00"  # from updated_at
    assert docs[4]["completed_at"] == "2026-10-31T09:00:00"  # falls back to created_at
    assert "completed_at" not in docs[2]

    snapshot = [dict(d) for d in db["swap_requests"].docs]
    second = asyncio.run(migrate(db))
    assert second["migrated"] == 0 and second["requests"] == []
    assert db["swap_requests"].docs == snapshot


def test_new_style_approval_is_never_migrated():
    """Approvals made under Credit hold are waiting for pickup and stay approved."""
    db = FakeDB()
    item = ObjectId()
    db["items"].docs.append({"_id": item, "title": "Coat", "owner_id": "o", "status": "pending"})
    db["swap_requests"].docs.extend(
        [
            {"_id": 1, "status": "approved", "item_id": str(item), "updated_at": "2026-12-10"},
            {"_id": 2, "status": "approved", "item_id": str(item), "updated_at": "2026-12-11",
             "approved_at": "2026-12-11"},
        ]
    )

    asyncio.run(migrate(db))

    assert db["swap_requests"].docs[1]["status"] == "approved"


def test_migration_never_touches_credits_or_items():
    db = _seed()
    items_before = [dict(d) for d in db["items"].docs]
    tx_before = [dict(d) for d in db["transactions"].docs]

    asyncio.run(migrate(db))

    assert db["items"].docs == items_before
    assert db["transactions"].docs == tx_before
