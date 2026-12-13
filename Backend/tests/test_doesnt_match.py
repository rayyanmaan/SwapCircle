"""Doesn't match at pickup: the buyer turns the item down and gets their credits back."""

from unittest.mock import AsyncMock, patch

import pytest

from tests.swap_world import SwapWorld


@pytest.fixture
def world():
    with SwapWorld(item_credits=3.0) as w:
        yield w


def _approved(world):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    return request_id


def _available_ids(world, user="third"):
    res = world.call("GET", "/items/", user, params={"status": "available"})
    assert res.status_code == 200, res.text
    return [item["id"] for item in res.json()]


# ---- the decline itself ------------------------------------------------------


def test_decline_refunds_exactly_the_held_credits(world):
    request_id = _approved(world)
    assert world.balances["buyer"] == 7.0

    res = world.decline(request_id, "wrong_size")

    assert res.status_code == 200, res.text
    assert res.json()["status"] == "declined_at_pickup"
    assert res.json()["message"] == "Your 3 credits are back."
    assert world.balances == {"owner": 10.0, "buyer": 10.0, "third": 10.0}
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]
    assert world.payments_to("owner") == []


def test_decline_stores_reason_note_and_time(world):
    request_id = _approved(world)

    world.decline(request_id, "damaged", note="  Stain on the sleeve  ")

    doc = world.swap_doc(request_id)
    assert doc["status"] == "declined_at_pickup"
    assert doc["decline_reason"] == "damaged"
    assert doc["decline_note"] == "Stain on the sleeve"
    assert doc["declined_at"]


def test_decline_puts_the_item_back_in_browse(world):
    request_id = _approved(world)
    assert world.item_id not in _available_ids(world)

    world.decline(request_id)

    assert world.item_doc()["status"] == "available"
    assert world.item_id in _available_ids(world)


def test_item_can_be_requested_again_after_a_decline(world):
    world.decline(_approved(world))

    res = world.call("POST", f"/swaps/items/{world.item_id}/request", "third")

    assert res.status_code == 200, res.text
    assert world.balances["third"] == 7.0


def test_decline_releases_held_credits(world):
    request_id = _approved(world)
    assert world.call("GET", "/auth/me", "buyer").json()["held_credits"] == 3.0

    world.decline(request_id)

    assert world.call("GET", "/auth/me", "buyer").json()["held_credits"] == 0


def test_one_credit_message_is_singular():
    with SwapWorld(item_credits=1.0) as world:
        res = world.decline(_approved(world))
        assert res.json()["message"] == "Your 1 credit is back."


# ---- reasons and notes -------------------------------------------------------


@pytest.mark.parametrize("reason", ["damaged", "wrong_size", "not_as_pictured"])
def test_each_reason_works_without_a_note(world, reason):
    request_id = _approved(world)
    res = world.decline(request_id, reason)
    assert res.status_code == 200, res.text
    assert world.swap_doc(request_id)["decline_note"] is None


def test_other_without_a_note_is_422(world):
    request_id = _approved(world)

    for note in (None, "", "   "):
        res = world.decline(request_id, "other", note=note)
        assert res.status_code == 422

    assert world.swap_doc(request_id)["status"] == "approved"
    assert world.refunds_to("buyer") == []


def test_other_with_a_note_works(world):
    request_id = _approved(world)
    res = world.decline(request_id, "other", note="Zip is broken")
    assert res.status_code == 200, res.text
    assert world.swap_doc(request_id)["decline_reason"] == "other"


def test_unknown_reason_is_422(world):
    request_id = _approved(world)
    assert world.decline(request_id, "too_expensive").status_code == 422
    assert world.call(
        "POST", f"/swaps/requests/{request_id}/decline-at-pickup", "buyer", json={}
    ).status_code == 422
    assert world.swap_doc(request_id)["status"] == "approved"


def test_note_over_300_characters_is_422(world):
    request_id = _approved(world)
    assert world.decline(request_id, "damaged", note="x" * 301).status_code == 422
    assert world.decline(request_id, "damaged", note="x" * 300).status_code == 200


# ---- guarded update: decline vs Got it ---------------------------------------


def test_decline_after_got_it_is_400(world):
    request_id = _approved(world)
    assert world.confirm(request_id).status_code == 200

    res = world.decline(request_id)

    assert res.status_code == 400
    assert world.refunds_to("buyer") == []
    assert world.swap_doc(request_id)["status"] == "completed"
    assert world.item_doc()["status"] == "swapped"


def test_got_it_after_decline_is_400(world):
    request_id = _approved(world)
    assert world.decline(request_id).status_code == 200

    res = world.confirm(request_id)

    assert res.status_code == 400
    assert world.payments_to("owner") == []
    assert world.swap_doc(request_id)["status"] == "declined_at_pickup"
    assert world.item_doc()["status"] == "available"


def test_declining_twice_refunds_once(world):
    request_id = _approved(world)
    assert world.decline(request_id).status_code == 200
    assert world.decline(request_id).status_code == 400
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]


def test_decline_racing_got_it_moves_credits_once(world):
    """Both calls read the swap as approved; only the first guarded update wins."""
    from services import swap_service

    request_id = _approved(world)
    stale = dict(world.swap_doc(request_id), id=request_id)
    stale.pop("_id")

    with patch.object(swap_service, "get_swap_request", AsyncMock(return_value=stale)):
        first = world.confirm(request_id)
        second = world.decline(request_id)

    assert first.status_code == 200
    assert second.status_code == 400
    assert world.payments_to("owner") == [("owner", 3.0, "swap_credit")]
    assert world.refunds_to("buyer") == []


def test_decline_while_pending_is_400(world):
    request_id = world.request_swap()
    res = world.decline(request_id)
    assert res.status_code == 400
    assert world.refunds_to("buyer") == []


# ---- who can decline ----------------------------------------------------------


@pytest.mark.parametrize("user", ["owner", "third"])
def test_only_the_buyer_can_decline(world, user):
    request_id = _approved(world)

    res = world.decline(request_id, user=user)

    assert res.status_code == 403
    assert world.swap_doc(request_id)["status"] == "approved"
    assert world.ledger[-1][0] == "buyer"  # only the original hold
    assert len(world.ledger) == 1


def test_decline_needs_a_signed_in_user(world):
    request_id = _approved(world)
    res = world.call(
        "POST",
        f"/swaps/requests/{request_id}/decline-at-pickup",
        json={"reason": "damaged"},
    )
    assert res.status_code == 401


def test_decline_unknown_request_is_404(world):
    res = world.decline("6b1a95f1c2686ccec3d92999")
    assert res.status_code == 404


# ---- the owner hears about it --------------------------------------------------


def test_owner_is_notified_with_the_reason(world):
    request_id = _approved(world)
    world.notify_mock.reset_mock()

    world.decline(request_id, "wrong_size")

    world.notify_mock.assert_awaited_once()
    kwargs = world.notify_mock.await_args.kwargs
    assert kwargs["user_id"] == "owner"
    assert kwargs["event_type"] == "declined_at_pickup"
    assert kwargs["message"] == "buyer declined Olive jacket at pickup. Reason: wrong size."
    assert kwargs["metadata"]["decline_reason"] == "wrong_size"


def test_failed_notification_still_declines_once(world):
    request_id = _approved(world)
    world.notify_mock.side_effect = RuntimeError("notifications down")

    res = world.decline(request_id)

    assert res.status_code == 200
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]
    assert world.swap_doc(request_id)["status"] == "declined_at_pickup"


def test_history_shows_the_decline_to_both_people(world):
    request_id = _approved(world)
    world.decline(request_id, "not_as_pictured", note="Darker in person")

    for user in ("buyer", "owner"):
        history = world.call("GET", "/swaps/history", user).json()
        assert [s["id"] for s in history] == [request_id]
        assert history[0]["status"] == "declined_at_pickup"
        assert history[0]["decline_reason"] == "not_as_pictured"
        assert history[0]["decline_note"] == "Darker in person"
    assert world.call("GET", "/swaps/history", "third").json() == []


# ---- failures: the item stays reserved until the decline settles ----------------


def _third_request(world):
    return world.call("POST", f"/swaps/items/{world.item_id}/request", "third")


def test_item_lookup_failure_changes_nothing_and_retry_works(world):
    from services import storage_service

    request_id = _approved(world)
    with patch.object(
        storage_service, "get_item", AsyncMock(side_effect=RuntimeError("read failed"))
    ):
        res = world.decline(request_id)

    assert res.status_code == 500
    assert world.swap_doc(request_id)["status"] == "approved"
    assert world.refunds_to("buyer") == []

    assert world.decline(request_id).status_code == 200
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]


def test_failed_refund_keeps_the_item_reserved_and_retry_finishes(world):
    request_id = _approved(world)
    world.refund_mock.side_effect = RuntimeError("ledger down")

    res = world.decline(request_id, "wrong_size", note="Runs small")

    assert res.status_code == 500
    doc = world.swap_doc(request_id)
    assert doc["status"] == "declined_at_pickup"
    assert doc["decline_settled"] is False
    assert world.balances["buyer"] == 7.0
    assert world.item_doc()["status"] == "pending"
    assert _third_request(world).status_code == 400  # still reserved
    assert world.call("GET", "/auth/me", "buyer").json()["held_credits"] == 3.0
    assert world.confirm(request_id).status_code == 400  # no Got it after a decline

    world.refund_mock.side_effect = world._refund
    retry = world.decline(request_id, "damaged")  # a retry keeps the first reason

    assert retry.status_code == 200, retry.text
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]
    doc = world.swap_doc(request_id)
    assert doc["decline_settled"] is True
    assert doc["decline_reason"] == "wrong_size"
    assert doc["decline_note"] == "Runs small"
    assert world.item_doc()["status"] == "available"
    assert world.payments_to("owner") == []


def test_another_buyer_cannot_take_the_item_while_the_refund_runs(world):
    """Another request arrives mid-refund, then the refund fails."""
    request_id = _approved(world)
    seen = {}

    async def refund_then_fail(*args, **kwargs):
        seen["third"] = _third_request(world).status_code
        raise RuntimeError("ledger down")

    world.refund_mock.side_effect = refund_then_fail

    assert world.decline(request_id).status_code == 500

    assert seen["third"] == 400
    active = [
        d for d in world.db["swap_requests"].docs if d["status"] in ("pending", "approved")
    ]
    assert active == []
    assert world.balances["third"] == 10.0
    assert world.item_doc()["status"] == "pending"

    world.refund_mock.side_effect = world._refund
    assert world.decline(request_id).status_code == 200
    assert world.item_doc()["status"] == "available"
    assert _third_request(world).status_code == 200


def test_refund_that_landed_but_errored_is_not_repeated(world):
    request_id = _approved(world)

    async def refund_then_error(*args, **kwargs):
        await world._refund(*args, **kwargs)
        raise RuntimeError("timed out after writing")

    world.refund_mock.side_effect = refund_then_error
    assert world.decline(request_id).status_code == 500
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]

    world.refund_mock.side_effect = world._refund
    assert world.decline(request_id).status_code == 200
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]
    assert world.balances["buyer"] == 10.0


def test_failed_relist_after_refund_retries_the_relist_only(world):
    from services import storage_service

    request_id = _approved(world)
    with patch.object(
        storage_service,
        "release_item_reservation",
        AsyncMock(side_effect=RuntimeError("db down")),
    ):
        res = world.decline(request_id)

    assert res.status_code == 500
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]
    assert world.item_doc()["status"] == "pending"
    assert world.swap_doc(request_id)["decline_settled"] is False
    assert world.call("GET", "/auth/me", "buyer").json()["held_credits"] == 0

    assert world.decline(request_id).status_code == 200
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]
    assert world.item_doc()["status"] == "available"
    assert world.swap_doc(request_id)["decline_settled"] is True


def test_a_decline_in_progress_cannot_be_settled_twice_at_once(world):
    from datetime import datetime

    request_id = _approved(world)
    world.refund_mock.side_effect = RuntimeError("ledger down")
    world.decline(request_id)
    world.refund_mock.side_effect = world._refund

    # Another call is mid-refund right now
    world.swap_doc(request_id)["refund_claimed_at"] = datetime.now().isoformat()
    res = world.decline(request_id)

    assert res.status_code == 409
    assert world.refunds_to("buyer") == []


def test_a_stale_refund_claim_is_taken_over(world):
    request_id = _approved(world)
    world.refund_mock.side_effect = RuntimeError("ledger down")
    world.decline(request_id)
    world.refund_mock.side_effect = world._refund

    world.swap_doc(request_id)["refund_claimed_at"] = "2026-01-01T00:00:00"
    assert world.decline(request_id).status_code == 200
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]


def test_a_settled_decline_cannot_be_retried(world):
    request_id = _approved(world)
    assert world.decline(request_id).status_code == 200
    assert world.decline(request_id).status_code == 400
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]


def test_older_declines_without_the_settled_flag_are_left_alone(world):
    request_id = _approved(world)
    doc = world.swap_doc(request_id)
    doc.update(status="declined_at_pickup", decline_reason="damaged")

    assert world.decline(request_id).status_code == 400
    assert world.refunds_to("buyer") == []


def test_owner_is_notified_once_across_retries(world):
    request_id = _approved(world)
    world.notify_mock.reset_mock()
    world.refund_mock.side_effect = RuntimeError("ledger down")
    world.decline(request_id)
    world.refund_mock.side_effect = world._refund
    world.decline(request_id)

    world.notify_mock.assert_awaited_once()


# ---- a decline that stopped part way, then a retry ------------------------------------------


def test_decline_retry_finishes_a_refund_whose_balance_update_failed(world):
    request_id = _approved(world)

    async def ledger_only(user_id, amount, reference_id=None, **kwargs):
        world.references.add(reference_id)
        raise RuntimeError("balance update failed after ledger insert")

    world.refund_mock.side_effect = ledger_only
    assert world.decline(request_id).status_code == 500
    assert world.balances["buyer"] == 7.0

    world.refund_mock.side_effect = world._refund
    assert world.decline(request_id).status_code == 200
    assert world.balances["buyer"] == 10.0


def test_decline_retry_never_releases_a_newer_buyers_reservation(world):
    from services import swap_service

    request_id = _approved(world)
    real_update = swap_service.update_swap_request_where

    async def fail_settled_marker(rid, conditions, set_fields=None, unset_fields=None):
        if (set_fields or {}).get("decline_settled") is True:
            raise RuntimeError("stopped after relisting")
        return await real_update(rid, conditions, set_fields, unset_fields)

    with patch.object(swap_service, "update_swap_request_where", side_effect=fail_settled_marker):
        assert world.decline(request_id).status_code == 500
    assert world.item_doc()["status"] == "available"

    next_request = world.request_swap(user="third")
    assert world.decline(request_id).status_code == 200

    assert world.swap_doc(request_id)["decline_settled"] is True
    assert world.swap_doc(next_request)["status"] == "pending"
    assert world.item_doc()["status"] == "pending"
    assert world.refunds_to("buyer") == [("buyer", 3.0, "credit_add")]
