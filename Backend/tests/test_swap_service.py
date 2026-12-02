"""Swap service tests.

These used to be skipped integration tests that needed a live MongoDB. They
now run against the in-memory FakeDB, and cover the Credit hold helpers:
the guarded status transition, held credits and ended-swap history.
"""

from unittest.mock import AsyncMock, patch

import pytest

from services import swap_service
from tests.fake_mongo import FakeDB


@pytest.fixture
def db():
    fake = FakeDB()
    with patch("services.swap_service.get_db", return_value=fake), patch(
        "services.swap_service._get_db_optional", return_value=fake
    ), patch(
        "services.storage_service.get_item", AsyncMock(return_value=None)
    ):
        yield fake


@pytest.mark.asyncio
async def test_create_swap_request(db):
    req = await swap_service.create_swap_request(
        item_id="item_test_1", requester_id="user_test_1", credits_required=1, owner_id="owner_1"
    )

    assert req["item_id"] == "item_test_1"
    assert req["requester_id"] == "user_test_1"
    assert req["owner_id"] == "owner_1"
    assert req["status"] == "pending"


@pytest.mark.asyncio
async def test_update_swap_request(db):
    req = await swap_service.create_swap_request(
        item_id="item_test_2", requester_id="user_test_2", credits_required=2
    )

    updated = await swap_service.update_swap_request(req["id"], "cancelled")
    assert updated["status"] == "cancelled"


@pytest.mark.asyncio
async def test_get_requests_for_requester(db):
    req = await swap_service.create_swap_request(
        item_id="item_test_3", requester_id="user_abc", credits_required=1
    )

    results = await swap_service.get_requests_for_requester("user_abc")
    assert any(r["id"] == req["id"] for r in results)


@pytest.mark.asyncio
async def test_transition_only_moves_from_expected_status(db):
    req = await swap_service.create_swap_request("item", "buyer", 2, owner_id="owner")

    approved = await swap_service.transition_swap_request(
        req["id"], "pending", "approved", {"approved_at": "2026-12-11T10:00:00"}
    )
    assert approved["status"] == "approved"
    assert approved["approved_at"] == "2026-12-11T10:00:00"

    # A second approval finds the request no longer pending.
    assert await swap_service.transition_swap_request(req["id"], "pending", "approved") is None

    first = await swap_service.transition_swap_request(req["id"], "approved", "completed")
    second = await swap_service.transition_swap_request(req["id"], "approved", "completed")
    assert first["status"] == "completed"
    assert second is None


@pytest.mark.asyncio
async def test_held_credits_counts_pending_and_approved_only(db):
    await swap_service.create_swap_request("i1", "buyer", 2, owner_id="o")
    b = await swap_service.create_swap_request("i2", "buyer", 3, owner_id="o")
    c = await swap_service.create_swap_request("i3", "buyer", 5, owner_id="o")
    await swap_service.create_swap_request("i4", "someone_else", 7, owner_id="o")
    await swap_service.transition_swap_request(b["id"], "pending", "approved")
    await swap_service.transition_swap_request(c["id"], "pending", "cancelled")

    assert await swap_service.get_held_credits("buyer") == 5.0  # 2 pending + 3 approved

    await swap_service.transition_swap_request(b["id"], "approved", "completed")
    assert await swap_service.get_held_credits("buyer") == 2.0


@pytest.mark.asyncio
async def test_ended_swaps_are_completed_ones_for_either_side(db):
    done = await swap_service.create_swap_request("i1", "buyer", 2, owner_id="owner")
    await swap_service.create_swap_request("i2", "buyer", 2, owner_id="owner")  # pending
    approved = await swap_service.create_swap_request("i3", "buyer", 2, owner_id="owner")
    await swap_service.transition_swap_request(approved["id"], "pending", "approved")
    await swap_service.transition_swap_request(done["id"], "pending", "approved")
    await swap_service.transition_swap_request(done["id"], "approved", "completed")

    for user in ("buyer", "owner"):
        ended = await swap_service.get_ended_swaps_for_user(user)
        assert [s["id"] for s in ended] == [done["id"]]
    assert await swap_service.get_ended_swaps_for_user("stranger") == []


@pytest.mark.asyncio
async def test_requests_for_owner_include_approved(db):
    p = await swap_service.create_swap_request("i1", "buyer", 1, owner_id="owner")
    a = await swap_service.create_swap_request("i2", "buyer", 1, owner_id="owner")
    await swap_service.create_swap_request("i3", "buyer", 1, owner_id="other_owner")
    await swap_service.transition_swap_request(a["id"], "pending", "approved")

    ids = {r["id"] for r in await swap_service.get_requests_for_owner("owner")}
    assert ids == {p["id"], a["id"]}
