"""Pickup deadline: approved swaps with no agreed pickup expire and refund the buyer."""

import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from services import pickup_deadline_service
from services.pickup_deadline_service import run_pickup_deadlines, to_iso
from tests.swap_world import SwapWorld


@pytest.fixture
def world():
    with SwapWorld(item_credits=3.0) as w:
        yield w


def _approved(world):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    return request_id


def _pickup_by(world, request_id):
    return datetime.fromisoformat(world.swap_doc(request_id)["pickup_by"])


def _run(now):
    return asyncio.run(run_pickup_deadlines(now))


def _notifications(world, event_type):
    return [
        c.kwargs
        for c in world.notify_mock.call_args_list
        if c.kwargs.get("event_type") == event_type
    ]


def _accept_pickup(world, request_id, pickup_time):
    """Stand-in for an accepted pickup (Pickup card sets these fields)."""
    world.swap_doc(request_id).update(
        {
            "pickup_time": to_iso(pickup_time),
            "pickup_spot": "Library entrance",
            "pickup_by": to_iso(pickup_deadline_service.pickup_by_for_accepted_pickup(pickup_time)),
        }
    )


def _held(world, user="buyer"):
    res = world.call("GET", "/auth/me", user)
    assert res.status_code == 200, res.text
    return res.json()["held_credits"]


# ---- approval sets the deadline -------------------------------------------------


def test_approval_sets_pickup_by_three_days_after_approval(world):
    request_id = _approved(world)
    doc = world.swap_doc(request_id)
    approved_at = datetime.fromisoformat(doc["approved_at"])
    assert _pickup_by(world, request_id) - approved_at == timedelta(days=3)


def test_swap_responses_include_the_deadline_fields(world):
    request_id = _approved(world)
    for user, key in (("buyer", "as_requester"), ("owner", "as_owner")):
        swap = world.call("GET", "/swaps/requests", user).json()[key][0]
        assert swap["id"] == request_id
        assert swap["pickup_by"] == world.swap_doc(request_id)["pickup_by"]
        assert swap["overdue"] is False


def test_accepted_pickup_moves_the_deadline_to_a_day_after_it():
    pickup_time = datetime(2027, 1, 14, 14, 0)
    assert pickup_deadline_service.pickup_by_for_accepted_pickup(pickup_time) == datetime(
        2027, 1, 15, 14, 0
    )


# ---- expiry --------------------------------------------------------------------


def test_nothing_happens_before_the_deadline(world):
    request_id = _approved(world)
    result = _run(_pickup_by(world, request_id) - timedelta(seconds=1))
    assert result == {"expired": [], "overdue": []}
    assert world.swap_doc(request_id)["status"] == "approved"
    assert world.item_doc()["status"] == "pending"
    assert world.balances["buyer"] == 7.0


def test_expires_refunds_the_buyer_once_and_lists_the_item_again(world):
    request_id = _approved(world)
    now = _pickup_by(world, request_id) + timedelta(seconds=1)

    result = _run(now)

    assert result["expired"] == [request_id]
    doc = world.swap_doc(request_id)
    assert doc["status"] == "expired"
    assert doc["expired_at"] == to_iso(now)
    assert doc["expiry_settled"] is True
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]
    assert world.payments_to("owner") == []
    assert world.balances == {"owner": 10.0, "buyer": 10.0, "third": 10.0}
    assert world.item_doc()["status"] == "available"
    assert _held(world) == 0


def test_running_twice_refunds_once(world):
    request_id = _approved(world)
    now = _pickup_by(world, request_id) + timedelta(hours=1)

    _run(now)
    _run(now + timedelta(hours=1))

    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]
    assert len(_notifications(world, "swap_expired")) == 2  # one each, not repeated


def test_two_runs_at_once_refund_once(world):
    request_id = _approved(world)
    now = _pickup_by(world, request_id) + timedelta(minutes=5)

    async def both():
        await asyncio.gather(run_pickup_deadlines(now), run_pickup_deadlines(now))

    asyncio.run(both())

    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]
    assert world.swap_doc(request_id)["status"] == "expired"
    assert len(_notifications(world, "swap_expired")) == 2


def test_expiry_notifies_both_people_with_how_it_ended(world):
    request_id = _approved(world)
    _run(_pickup_by(world, request_id) + timedelta(seconds=1))

    sent = {n["user_id"]: n for n in _notifications(world, "swap_expired")}
    assert set(sent) == {"buyer", "owner"}
    assert sent["buyer"]["message"] == (
        'Your swap for "Olive jacket" expired because no pickup was agreed. '
        "Your 3 credits are back."
    )
    assert sent["owner"]["message"] == (
        'Your swap for "Olive jacket" expired because no pickup was agreed. '
        "Your item is listed again."
    )
    assert all(n["request_id"] == request_id for n in sent.values())


def test_expired_item_can_be_requested_again(world):
    request_id = _approved(world)
    _run(_pickup_by(world, request_id) + timedelta(seconds=1))
    res = world.call("POST", f"/swaps/items/{world.item_id}/request", "third")
    assert res.status_code == 200, res.text


def test_one_credit_swap_reads_one_credit_is_back():
    assert pickup_deadline_service.expired_text_for_buyer(1) == (
        "This swap expired because no pickup was agreed. Your 1 credit is back."
    )


# ---- the lazy check --------------------------------------------------------------


def test_loading_swap_requests_expires_a_due_swap(world):
    request_id = _approved(world)
    world.swap_doc(request_id)["pickup_by"] = to_iso(datetime.now() - timedelta(minutes=1))

    res = world.call("GET", "/swaps/requests", "buyer")

    assert res.status_code == 200
    swap = res.json()["as_requester"][0]
    assert swap["status"] == "expired"
    assert swap["expired_at"]
    assert world.balances["buyer"] == 10.0
    # The owner's in-progress list no longer shows it.
    assert world.call("GET", "/swaps/requests", "owner").json()["as_owner"] == []


def test_history_lists_expired_swaps_for_both_people(world):
    request_id = _approved(world)
    world.swap_doc(request_id)["pickup_by"] = to_iso(datetime.now() - timedelta(minutes=1))

    for user in ("owner", "buyer"):
        res = world.call("GET", "/swaps/history", user)
        assert res.status_code == 200
        (swap,) = res.json()
        assert swap["id"] == request_id
        assert swap["status"] == "expired"
        assert swap["expired_at"]
    assert world.call("GET", "/swaps/history", "third").json() == []
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]


def test_a_failing_deadline_check_never_breaks_the_lists(world):
    _approved(world)
    with patch(
        "services.pickup_deadline_service.run_pickup_deadlines",
        AsyncMock(side_effect=RuntimeError("db down")),
    ):
        assert world.call("GET", "/swaps/requests", "buyer").status_code == 200
        assert world.call("GET", "/swaps/history", "buyer").status_code == 200


def test_swaps_approved_before_deadlines_get_three_days_from_now(world):
    request_id = _approved(world)
    world.swap_doc(request_id).pop("pickup_by")
    now = datetime(2027, 3, 1, 9, 0)

    result = _run(now)

    assert result["expired"] == []
    assert _pickup_by(world, request_id) == now + timedelta(days=3)
    assert world.swap_doc(request_id)["status"] == "approved"


# ---- Got it and Doesn't match against expiry ------------------------------------------


def test_got_it_after_expiry_is_refused_and_pays_nobody(world):
    request_id = _approved(world)
    _run(_pickup_by(world, request_id) + timedelta(seconds=1))

    assert world.confirm(request_id).status_code == 400
    assert world.decline(request_id).status_code == 400
    assert world.payments_to("owner") == []
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]


def test_got_it_before_the_check_runs_wins(world):
    request_id = _approved(world)
    assert world.confirm(request_id).status_code == 200

    result = _run(_pickup_by(world, request_id) + timedelta(days=1))

    assert result["expired"] == []
    assert world.swap_doc(request_id)["status"] == "completed"
    assert world.refunds_to("buyer") == []


# ---- accepted pickup: overdue, never expired -----------------------------------------


def test_overdue_pickup_stays_approved_pays_nobody_and_notifies_the_buyer_once(world):
    request_id = _approved(world)
    approved_at = datetime.fromisoformat(world.swap_doc(request_id)["approved_at"])
    _accept_pickup(world, request_id, approved_at + timedelta(days=2))
    now = _pickup_by(world, request_id) + timedelta(seconds=1)

    first = _run(now)
    second = _run(now + timedelta(hours=2))

    assert first == {"expired": [], "overdue": [request_id]}
    assert second == {"expired": [], "overdue": []}
    doc = world.swap_doc(request_id)
    assert doc["status"] == "approved"
    assert doc["overdue_notified_at"] == to_iso(now)
    assert world.refunds_to("buyer") == []
    assert world.payments_to("owner") == []
    assert world.balances["buyer"] == 7.0
    assert world.item_doc()["status"] == "pending"

    sent = _notifications(world, "pickup_overdue")
    assert len(sent) == 1
    assert sent[0]["user_id"] == "buyer"
    assert sent[0]["message"] == (
        "Did you get Olive jacket? Tap Got it or Doesn't match to finish the swap."
    )


def test_accepted_pickup_is_not_overdue_before_its_deadline(world):
    request_id = _approved(world)
    approved_at = datetime.fromisoformat(world.swap_doc(request_id)["approved_at"])
    _accept_pickup(world, request_id, approved_at + timedelta(days=5))

    # Well past the 3-day window, but before the accepted pickup's deadline.
    result = _run(approved_at + timedelta(days=4))

    assert result == {"expired": [], "overdue": []}
    assert world.swap_doc(request_id)["status"] == "approved"


def test_both_people_see_an_overdue_swap(world):
    request_id = _approved(world)
    _accept_pickup(world, request_id, datetime.now() - timedelta(days=2))

    buyer_swap = world.call("GET", "/swaps/requests", "buyer").json()["as_requester"][0]
    owner_swap = world.call("GET", "/swaps/requests", "owner").json()["as_owner"][0]

    assert buyer_swap["overdue"] is True
    assert owner_swap["overdue"] is True
    assert buyer_swap["status"] == "approved"


def test_got_it_still_works_on_an_overdue_swap(world):
    request_id = _approved(world)
    _accept_pickup(world, request_id, datetime.now() - timedelta(days=2))
    _run(datetime.now())

    assert world.confirm(request_id).status_code == 200
    assert world.payments_to("owner") == [("owner", 3.0, "swap_credit")]


def test_failed_overdue_notification_is_retried(world):
    request_id = _approved(world)
    _accept_pickup(world, request_id, datetime.now() - timedelta(days=2))
    world.notify_mock.side_effect = [RuntimeError("down")]

    assert _run(datetime.now())["overdue"] == []
    assert "overdue_notified_at" not in world.swap_doc(request_id)

    world.notify_mock.side_effect = None
    assert _run(datetime.now())["overdue"] == [request_id]


# ---- ended swaps are never touched -------------------------------------------------------


@pytest.mark.parametrize("ending", ["confirm", "decline", "reject", "cancel"])
def test_ended_swaps_are_never_touched(world, ending):
    request_id = world.request_swap()
    if ending == "reject":
        res = world.call(
            "POST", f"/swaps/items/{world.item_id}/requests/{request_id}/reject", "owner"
        )
    elif ending == "cancel":
        res = world.call("POST", f"/swaps/items/{world.item_id}/cancel", "buyer")
    else:
        assert world.approve(request_id).status_code == 200
        res = world.confirm(request_id) if ending == "confirm" else world.decline(request_id)
    assert res.status_code == 200, res.text
    before = dict(world.swap_doc(request_id))
    ledger = list(world.ledger)
    world.notify_mock.reset_mock()
    # An old deadline left on the document must not matter.
    world.swap_doc(request_id)["pickup_by"] = to_iso(datetime(2020, 1, 1))
    before["pickup_by"] = world.swap_doc(request_id)["pickup_by"]

    _run(datetime(2030, 1, 1))

    assert world.swap_doc(request_id) == before
    assert world.ledger == ledger
    assert world.notify_mock.call_count == 0


def test_pending_swaps_are_never_expired(world):
    request_id = world.request_swap()
    world.swap_doc(request_id)["pickup_by"] = to_iso(datetime(2020, 1, 1))

    _run(datetime(2030, 1, 1))

    assert world.swap_doc(request_id)["status"] == "pending"
    assert world.refunds_to("buyer") == []


# ---- failures part way through an expiry --------------------------------------------------


def test_failed_refund_keeps_the_item_reserved_and_the_next_run_finishes(world):
    request_id = _approved(world)
    now = _pickup_by(world, request_id) + timedelta(seconds=1)
    world.refund_mock.side_effect = [RuntimeError("ledger down")]

    _run(now)

    doc = world.swap_doc(request_id)
    assert doc["status"] == "expired"
    assert doc["expiry_settled"] is False
    assert "refund_claimed_at" not in doc
    assert world.item_doc()["status"] == "pending"
    assert _held(world) == 3.0  # still shown as on hold until it is refunded
    assert _notifications(world, "swap_expired") == []

    world.refund_mock.side_effect = world._refund
    _run(now + timedelta(minutes=15))

    assert world.swap_doc(request_id)["expiry_settled"] is True
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]
    assert world.item_doc()["status"] == "available"
    assert len(_notifications(world, "swap_expired")) == 2


def test_refund_that_went_through_but_reported_an_error_is_not_repeated(world):
    request_id = _approved(world)
    now = _pickup_by(world, request_id) + timedelta(seconds=1)

    async def written_then_failed(*args, **kwargs):
        await world._refund(*args, **kwargs)
        raise RuntimeError("timeout after write")

    world.refund_mock.side_effect = written_then_failed
    _run(now)
    world.refund_mock.side_effect = world._refund
    _run(now + timedelta(minutes=15))

    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]
    assert world.swap_doc(request_id)["expiry_settled"] is True


def test_another_buyer_cannot_take_the_item_while_the_refund_is_pending(world):
    request_id = _approved(world)
    world.refund_mock.side_effect = [RuntimeError("ledger down")]
    _run(_pickup_by(world, request_id) + timedelta(seconds=1))

    res = world.call("POST", f"/swaps/items/{world.item_id}/request", "third")
    assert res.status_code == 400


# ---- a refund or relisting that stops part way -------------------------------------------


def test_expiry_finishes_a_refund_whose_balance_update_failed(world):
    # The ledger entry was written, then the balance update failed.
    request_id = _approved(world)
    now = _pickup_by(world, request_id) + timedelta(seconds=1)

    async def ledger_only(user_id, amount, reference_id=None, **kwargs):
        world.references.add(reference_id)
        raise RuntimeError("balance update failed after ledger insert")

    world.refund_mock.side_effect = ledger_only
    _run(now)
    assert world.balances["buyer"] == 7.0
    assert world.swap_doc(request_id)["expiry_settled"] is False

    world.refund_mock.side_effect = world._refund
    _run(now + timedelta(minutes=15))

    assert world.balances["buyer"] == 10.0
    assert world.swap_doc(request_id)["expiry_settled"] is True


def test_the_reservation_records_its_request(world):
    request_id = world.request_swap()
    assert world.item_doc()["reserved_for_request_id"] == request_id


def test_retrying_an_old_expiry_never_releases_a_newer_buyers_reservation(world):
    from services import swap_service

    request_id = _approved(world)
    now = _pickup_by(world, request_id) + timedelta(seconds=1)
    real_update = swap_service.update_swap_request_where

    async def fail_settled_marker(rid, conditions, set_fields=None, unset_fields=None):
        if (set_fields or {}).get("expiry_settled") is True:
            raise RuntimeError("stopped after relisting")
        return await real_update(rid, conditions, set_fields, unset_fields)

    with patch.object(swap_service, "update_swap_request_where", side_effect=fail_settled_marker):
        _run(now)
    assert world.item_doc()["status"] == "available"
    assert world.swap_doc(request_id)["expiry_settled"] is False

    next_request = world.request_swap(user="third")
    _run(now + timedelta(minutes=15))

    assert world.swap_doc(request_id)["expiry_settled"] is True
    assert world.swap_doc(next_request)["status"] == "pending"
    assert world.item_doc()["status"] == "pending"
    assert world.item_doc()["reserved_for_request_id"] == next_request
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]


def test_an_item_reserved_before_reservations_named_their_request_is_still_released(world):
    request_id = _approved(world)
    world.item_doc().pop("reserved_for_request_id")

    _run(_pickup_by(world, request_id) + timedelta(seconds=1))

    assert world.item_doc()["status"] == "available"


def test_overdue_reminder_is_retried_after_the_item_lookup_fails(world):
    request_id = _approved(world)
    _accept_pickup(world, request_id, datetime.now() - timedelta(days=2))

    with patch(
        "services.storage_service.get_item",
        AsyncMock(side_effect=RuntimeError("read failed")),
    ):
        assert _run(datetime.now())["overdue"] == []
    assert "overdue_notified_at" not in world.swap_doc(request_id)

    assert _run(datetime.now())["overdue"] == [request_id]
    assert len(_notifications(world, "pickup_overdue")) == 1


def test_one_failing_overdue_swap_does_not_stop_the_others(world):
    first = _approved(world)
    _accept_pickup(world, first, datetime.now() - timedelta(days=2))
    world.notify_mock.side_effect = [RuntimeError("down"), {"id": "n2"}]
    # A second overdue swap on another item.
    from bson import ObjectId

    other = dict(world.swap_doc(first), _id=ObjectId(), item_id="missing-item")
    other.pop("overdue_notified_at", None)
    world.db["swap_requests"].docs.append(other)

    result = _run(datetime.now())

    assert result["overdue"] == [str(other["_id"])]
    assert "overdue_notified_at" not in world.swap_doc(first)
