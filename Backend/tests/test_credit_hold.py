"""Credit hold: the owner is paid only when the buyer confirms with Got it."""

import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from main import app
from tests.swap_world import SwapWorld


@pytest.fixture
def world():
    with SwapWorld(item_credits=3.0) as w:
        yield w


def _approved(world):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    return request_id


# ---- approve -------------------------------------------------------------


def test_approve_does_not_pay_owner_and_item_stays_pending(world):
    request_id = world.request_swap()
    assert world.balances == {"owner": 10.0, "buyer": 7.0, "third": 10.0}

    res = world.approve(request_id)

    assert res.status_code == 200
    assert world.balances["owner"] == 10.0
    assert world.payments_to("owner") == []
    assert world.item_doc()["status"] == "pending"
    doc = world.swap_doc(request_id)
    assert doc["status"] == "approved"
    assert doc["approved_at"]
    assert doc["owner_id"] == "owner"


def test_approve_twice_is_rejected(world):
    request_id = _approved(world)
    res = world.approve(request_id)
    assert res.status_code == 400


# ---- confirm (Got it) ----------------------------------------------------


def test_confirm_pays_owner_and_completes(world):
    request_id = _approved(world)

    res = world.confirm(request_id)

    assert res.status_code == 200
    assert res.json()["message"] == "Swap complete."
    assert world.balances["owner"] == 13.0
    assert world.balances["buyer"] == 7.0
    assert world.payments_to("owner") == [("owner", 3.0, "swap_credit")]
    doc = world.swap_doc(request_id)
    assert doc["status"] == "completed"
    assert doc["completed_at"]
    assert world.item_doc()["status"] == "swapped"


def test_confirm_twice_pays_once(world):
    request_id = _approved(world)
    assert world.confirm(request_id).status_code == 200

    second = world.confirm(request_id)

    assert second.status_code == 400
    assert world.balances["owner"] == 13.0
    assert len(world.payments_to("owner")) == 1


def test_racing_confirm_with_stale_read_pays_once(world):
    """Two taps that both read the request as approved: only the guarded
    update decides, so the second one never pays."""
    request_id = _approved(world)
    stale = {**world.swap_doc(request_id), "id": request_id}
    stale.pop("_id")
    assert world.confirm(request_id).status_code == 200

    with patch("services.swap_service.get_swap_request", AsyncMock(return_value=stale)):
        second = world.confirm(request_id)

    assert second.status_code == 400
    assert len(world.payments_to("owner")) == 1


@pytest.mark.parametrize("user", ["owner", "third"])
def test_only_buyer_can_confirm(world, user):
    request_id = _approved(world)
    res = world.confirm(request_id, user=user)
    assert res.status_code == 403
    assert world.swap_doc(request_id)["status"] == "approved"
    assert world.payments_to("owner") == []


def test_confirm_requires_login(world):
    request_id = _approved(world)
    assert world.confirm(request_id, user=None).status_code == 401


def test_confirm_unknown_request_is_404(world):
    assert world.confirm("64b000000000000000000000").status_code == 404


def test_confirm_pending_request_is_400(world):
    request_id = world.request_swap()
    res = world.confirm(request_id)
    assert res.status_code == 400
    assert world.payments_to("owner") == []


def test_confirm_notifies_owner(world):
    request_id = _approved(world)
    world.notify_mock.reset_mock()
    world.confirm(request_id)

    [kwargs] = [
        c.kwargs
        for c in world.notify_mock.call_args_list
        if c.kwargs["event_type"] == "swap_completed"
    ]
    assert kwargs["user_id"] == "owner"
    assert kwargs["message"] == "You received 3 credits for Olive jacket."


def test_failed_payment_puts_request_back_to_approved(world):
    request_id = _approved(world)
    world.add_credits_mock.side_effect = RuntimeError("db down")

    res = world.confirm(request_id)

    assert res.status_code == 500
    assert world.swap_doc(request_id)["status"] == "approved"
    assert world.item_doc()["status"] == "pending"


def test_item_write_failure_pays_nobody_and_can_be_retried(world):
    """The owner is paid only after the item is marked swapped."""
    request_id = _approved(world)
    failing = AsyncMock(side_effect=RuntimeError("write failed"))
    with patch("services.storage_service.upsert_item", failing):
        res = world.confirm(request_id)

    assert res.status_code == 500
    assert world.payments_to("owner") == []
    assert world.swap_doc(request_id)["status"] == "approved"
    assert world.item_doc()["status"] == "pending"

    retry = world.confirm(request_id)

    assert retry.status_code == 200
    assert world.payments_to("owner") == [("owner", 3.0, "swap_credit")]
    assert world.item_doc()["status"] == "swapped"
    assert world.swap_doc(request_id)["status"] == "completed"


def test_payout_is_tied_to_the_swap(world):
    request_id = _approved(world)

    assert world.confirm(request_id).status_code == 200

    kwargs = world.add_credits_mock.call_args.kwargs
    assert kwargs["reference_id"] == f"swap_payout:{request_id}"


def _pay_then_lose_the_reply(world):
    async def pay_then_raise(**kwargs):
        await world._add(**kwargs)
        raise RuntimeError("reply lost")

    return pay_then_raise


def test_payout_made_but_reported_an_error_stays_completed(world):
    """The credits were added but the call raised: the swap is not reopened,
    so it can't be declined at pickup (refunding the buyer) after the owner
    was paid."""
    request_id = _approved(world)
    world.add_credits_mock.side_effect = _pay_then_lose_the_reply(world)

    res = world.confirm(request_id)

    assert res.status_code == 200
    assert world.swap_doc(request_id)["status"] == "completed"
    assert world.item_doc()["status"] == "swapped"
    assert world.payments_to("owner") == [("owner", 3.0, "swap_credit")]
    assert world.decline(request_id).status_code == 400
    assert world.balances["buyer"] == 7.0


def test_an_unconfirmed_payout_keeps_the_swap_completed_and_is_finished_once(world):
    """The payout went through but neither the call nor the check could
    confirm it: the swap stays completed (so it can't be declined at pickup
    afterwards) and the scheduled job finishes the payout, once."""
    from services import credit_followup_service

    request_id = _approved(world)
    world.add_credits_mock.side_effect = _pay_then_lose_the_reply(world)
    with patch(
        "services.credit_service.credit_reference_applied",
        AsyncMock(side_effect=RuntimeError("db down")),
    ):
        res = world.confirm(request_id)

    assert res.status_code == 200
    assert world.swap_doc(request_id)["status"] == "completed"
    assert world.decline(request_id).status_code == 400
    assert world.swap_doc(request_id)["credit_due"]["reference_id"] == f"swap_payout:{request_id}"

    world.add_credits_mock.side_effect = world._add
    assert asyncio.run(
        credit_followup_service.run_credit_followups(datetime.now() + timedelta(minutes=3))
    ) == 1
    assert world.payments_to("owner") == [("owner", 3.0, "swap_credit")]
    assert world.balances["owner"] == 13.0
    assert "credit_due" not in world.swap_doc(request_id)


def test_failed_notification_still_completes_once(world):
    request_id = _approved(world)
    world.notify_mock.side_effect = RuntimeError("notifications down")

    res = world.confirm(request_id)

    assert res.status_code == 200
    assert world.payments_to("owner") == [("owner", 3.0, "swap_credit")]
    assert world.confirm(request_id).status_code == 400
    assert len(world.payments_to("owner")) == 1


# ---- reject / cancel stay single-refund ------------------------------------


def test_cancel_after_reject_refunds_once(world):
    request_id = world.request_swap()
    res = world.call(
        "POST", f"/swaps/items/{world.item_id}/requests/{request_id}/reject", "owner"
    )
    assert res.status_code == 200
    assert world.balances["buyer"] == 10.0

    again = world.call("POST", f"/swaps/items/{world.item_id}/cancel", "buyer")

    assert again.status_code == 404  # no pending request left to cancel
    assert world.balances["buyer"] == 10.0


def test_cannot_cancel_after_approval(world):
    _approved(world)
    res = world.call("POST", f"/swaps/items/{world.item_id}/cancel", "buyer")
    assert res.status_code == 404
    assert world.balances["buyer"] == 7.0


# ---- held credits ----------------------------------------------------------


def _held(world, user="buyer"):
    res = world.call("GET", "/auth/me", user)
    assert res.status_code == 200, res.text
    return res.json()["held_credits"]


def test_held_credits_follow_the_swap(world):
    assert _held(world) == 0
    request_id = world.request_swap()
    assert _held(world) == 3.0
    world.approve(request_id)
    assert _held(world) == 3.0
    world.confirm(request_id)
    assert _held(world) == 0
    assert _held(world, "owner") == 0


def test_held_credits_released_on_cancel(world):
    world.request_swap()
    world.call("POST", f"/swaps/items/{world.item_id}/cancel", "buyer")
    assert _held(world) == 0


# ---- listings and history ---------------------------------------------------


def test_owner_still_sees_approved_swap_and_buyer_sees_owner(world):
    request_id = _approved(world)

    owner_view = world.call("GET", "/swaps/requests", "owner").json()
    buyer_view = world.call("GET", "/swaps/requests", "buyer").json()

    assert [r["id"] for r in owner_view["as_owner"]] == [request_id]
    assert owner_view["as_owner"][0]["status"] == "approved"
    assert owner_view["as_owner"][0]["requester"]["username"] == "buyer"
    assert buyer_view["as_requester"][0]["owner"]["username"] == "owner"


def test_history_lists_completed_not_approved(world):
    request_id = _approved(world)
    assert world.call("GET", "/swaps/history", "buyer").json() == []

    world.confirm(request_id)

    for user in ("buyer", "owner"):
        history = world.call("GET", "/swaps/history", user).json()
        assert [s["id"] for s in history] == [request_id]
        assert history[0]["status"] == "completed"
    assert world.call("GET", "/swaps/history", "third").json() == []


# ---- item can't change under a held swap -----------------------------------


@pytest.mark.parametrize("approve_first", [False, True])
def test_owner_cannot_edit_or_delete_during_swap(world, approve_first):
    request_id = world.request_swap()
    if approve_first:
        world.approve(request_id)

    edit = world.call("PATCH", f"/items/{world.item_id}", "owner", json={"title": "New"})
    delete = world.call("DELETE", f"/items/{world.item_id}", "owner")

    assert edit.status_code == 400
    assert delete.status_code == 400
    assert world.item_doc()["title"] == "Olive jacket"


def test_owner_can_edit_after_swap_completes(world):
    request_id = _approved(world)
    world.confirm(request_id)
    edit = world.call("PATCH", f"/items/{world.item_id}", "owner", json={"title": "New"})
    assert edit.status_code == 200


def test_cannot_lock_item_mid_swap(world):
    world.request_swap()
    res = world.call("POST", f"/items/{world.item_id}/lock", "third")
    assert res.status_code == 400
    assert world.item_doc()["status"] == "pending"


# ---- old duplicate routes are gone ------------------------------------------


def test_old_item_swap_routes_removed():
    schema = app.openapi()["paths"]
    paths = {(m.upper(), path) for path, ops in schema.items() for m in ops}
    for method, path in [
        ("POST", "/items/{item_id}/swap"),
        ("POST", "/items/{item_id}/swap/{request_id}/approve"),
        ("POST", "/items/{item_id}/swap/{request_id}/reject"),
        ("GET", "/items/swap-requests"),
        ("GET", "/items/swap-history"),
    ]:
        assert (method, path) not in paths
    assert ("POST", "/swaps/requests/{request_id}/confirm") in paths
