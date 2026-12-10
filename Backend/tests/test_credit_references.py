"""Credit changes tied to a reference happen at most once: the buyer's hold
on a request, a paid top-up and the monthly membership bonus. A change that
went through but reported an error (for example a lost reply) is treated as
made, never undone or repeated."""

import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from bson import ObjectId

from config_defaults.credit_config import TIER_CURATOR
from routes import membership_routes
from services import credit_service
from tests.fake_mongo import FakeDB
from tests.swap_world import SwapWorld
from tests.test_credit_transactions import STANDALONE, FakeClient, _interleave

VALID_CARD = {
    "cardNumber": "4242424242424242",
    "expiryDate": "12/30",
    "cvv": "123",
    "cardholderName": "Test User",
}


# ---- the service: deductions with a reference --------------------------------


def _db(behaviour=STANDALONE, credits=10.0):
    db = FakeDB()
    db.client = FakeClient(behaviour)
    user_id = ObjectId()
    db["users"].docs.append({"_id": user_id, "credits": credits})
    return db, str(user_id)


def _run(db, coro_fn):
    async def go():
        with patch.object(credit_service, "_get_db_optional", return_value=db), patch.object(
            credit_service, "get_db", return_value=db
        ):
            return await coro_fn()

    return asyncio.run(go())


def _credits(db):
    return db["users"].docs[0]["credits"]


def _hold(user_id, ref="swap_hold:r1", amount=3.0):
    return credit_service.deduct_credits(user_id, amount, "swap_debit", reference_id=ref)


@pytest.mark.parametrize("behaviour", [None, STANDALONE])
def test_a_referenced_deduction_is_taken_once(behaviour):
    db, user_id = _db(behaviour)

    assert _run(db, lambda: _hold(user_id)) == 7.0
    assert _run(db, lambda: _hold(user_id)) == 7.0

    assert _credits(db) == 7.0
    assert len(db["transactions"].docs) == 1
    assert db["transactions"].docs[0]["reference_id"] == "swap_hold:r1"


@pytest.mark.parametrize("behaviour", [None, STANDALONE])
def test_concurrent_deductions_with_one_reference_take_it_once(behaviour):
    db, user_id = _db(behaviour)
    _interleave(db)

    async def many():
        await asyncio.gather(*[_hold(user_id) for _ in range(5)])

    _run(db, many)
    assert _credits(db) == 7.0
    assert len(db["transactions"].docs) == 1


def test_a_deduction_whose_reply_was_lost_is_not_taken_again():
    db, user_id = _db()
    real_write = db["users"].find_one_and_update
    lost = {"left": 1}

    async def write_then_lose_reply(*args, **kwargs):
        result = await real_write(*args, **kwargs)
        if lost["left"]:
            lost["left"] -= 1
            raise RuntimeError("write result lost")
        return result

    db["users"].find_one_and_update = write_then_lose_reply
    with pytest.raises(RuntimeError):
        _run(db, lambda: _hold(user_id))
    assert _run(db, lambda: credit_service.credit_reference_applied(user_id, "swap_hold:r1"))

    assert _run(db, lambda: _hold(user_id)) == 7.0
    assert _credits(db) == 7.0
    assert len(db["transactions"].docs) == 1


def test_a_refused_deduction_does_not_use_up_its_reference():
    db, user_id = _db(credits=2.0)

    with pytest.raises(ValueError, match="Insufficient credits"):
        _run(db, lambda: _hold(user_id))

    assert not _run(db, lambda: credit_service.credit_reference_applied(user_id, "swap_hold:r1"))
    assert _credits(db) == 2.0 and db["transactions"].docs == []


def test_an_older_change_with_its_ledger_entry_missing_gets_one_entry():
    """A reference applied by an older version whose ledger write failed: a
    repeat writes the missing entry once, without changing the balance."""
    db, user_id = _db()
    db["users"].docs[0]["applied_credit_refs"] = ["pickup_expired_refund:r1"]

    for _ in range(2):
        _run(
            db,
            lambda: credit_service.refund_credits(
                user_id=user_id, amount=3.0, reference_id="pickup_expired_refund:r1"
            ),
        )

    assert _credits(db) == 10.0
    assert len(db["transactions"].docs) == 1


# ---- the request hold ----------------------------------------------------------


@pytest.fixture
def world():
    with SwapWorld(item_credits=3.0) as w:
        yield w


def _requests(world):
    return world.db["swap_requests"].docs


def test_the_hold_is_tied_to_the_request(world):
    deduct = AsyncMock(side_effect=world._deduct)
    with patch("services.credit_service.deduct_credits", deduct):
        request_id = world.request_swap()

    assert deduct.call_args.kwargs["reference_id"] == f"swap_hold:{request_id}"


def test_a_hold_made_but_reported_as_an_error_still_creates_the_request(world):
    async def take_then_lose_reply(**kwargs):
        await world._deduct(**kwargs)
        raise RuntimeError("reply lost")

    with patch("services.credit_service.deduct_credits", AsyncMock(side_effect=take_then_lose_reply)):
        res = world.call("POST", f"/swaps/items/{world.item_id}/request", "buyer")

    assert res.status_code == 200
    assert world.balances["buyer"] == 7.0
    assert len(_requests(world)) == 1
    assert world.item_doc()["status"] == "pending"


def test_a_hold_that_failed_releases_the_item_and_charges_nothing(world):
    with patch(
        "services.credit_service.deduct_credits", AsyncMock(side_effect=RuntimeError("db down"))
    ):
        res = world.call("POST", f"/swaps/items/{world.item_id}/request", "buyer")

    assert res.status_code == 500
    assert world.balances["buyer"] == 10.0
    assert _requests(world) == []
    assert world.item_doc()["status"] == "available"


# ---- top-ups ---------------------------------------------------------------------


def _topup(client, mock_token):
    return client.post(
        "/credits/topup",
        json={"pack_id": "small", "cardData": VALID_CARD},
        headers={"Authorization": f"Bearer {mock_token}"},
    )


def test_a_topup_is_tied_to_its_payment(client, mock_token):
    with patch("services.credit_service.add_credits", new_callable=AsyncMock, return_value=15.0) as add:
        res = _topup(client, mock_token)

    assert res.status_code == 200
    assert add.call_args.kwargs["reference_id"] == f"topup:{res.json()['transaction_id']}"


def test_a_paid_topup_reported_as_an_error_still_succeeds(client, mock_token):
    """The card was charged and the credits were added; the user is told it
    worked rather than invited to pay again."""
    with patch(
        "services.credit_service.add_credits", new_callable=AsyncMock, side_effect=RuntimeError("reply lost")
    ), patch(
        "services.credit_service.credit_reference_applied", new_callable=AsyncMock, return_value=True
    ), patch("services.credit_service.get_user_balance", new_callable=AsyncMock, return_value=15.0):
        res = _topup(client, mock_token)

    assert res.status_code == 200
    assert res.json()["new_balance"] == 15.0


def test_a_topup_whose_credits_were_not_added_is_an_error(client, mock_token):
    with patch(
        "services.credit_service.add_credits", new_callable=AsyncMock, side_effect=RuntimeError("db down")
    ), patch(
        "services.credit_service.credit_reference_applied", new_callable=AsyncMock, return_value=False
    ):
        res = _topup(client, mock_token)

    assert res.status_code == 500


# ---- the monthly membership bonus -------------------------------------------------


def test_the_monthly_bonus_is_paid_once_when_two_requests_arrive_together():
    db, user_id = _db()
    _interleave(db)
    user = {"id": user_id, "membership_tier": TIER_CURATOR, "credits": 10.0}

    async def both():
        with patch.object(membership_routes, "update_user", AsyncMock()), patch.object(
            membership_routes, "get_user_by_id", AsyncMock(return_value=None)
        ):
            await asyncio.gather(
                membership_routes._grant_monthly_bonus_if_due(dict(user)),
                membership_routes._grant_monthly_bonus_if_due(dict(user)),
            )

    _run(db, both)
    assert _credits(db) == 13.0
    assert len(db["transactions"].docs) == 1
    assert db["transactions"].docs[0]["reference_id"].startswith("membership_bonus:")


# ---- giving back a pending request's hold: reject, cancel, failed creation -------


def _reject(world, request_id):
    return world.call(
        "POST", f"/swaps/items/{world.item_id}/requests/{request_id}/reject", "owner"
    )


def _cancel(world):
    return world.call("POST", f"/swaps/items/{world.item_id}/cancel", "buyer")


def _refund_then_lose_the_reply(world):
    async def refund_then_raise(**kwargs):
        await world._refund(**kwargs)
        raise RuntimeError("reply lost")

    return AsyncMock(side_effect=refund_then_raise)


def test_reject_and_cancel_tie_the_refund_to_the_request(world):
    first = world.request_swap()
    assert _reject(world, first).status_code == 200
    second = world.request_swap()
    assert _cancel(world).status_code == 200

    refs = [c.kwargs["reference_id"] for c in world.refund_mock.call_args_list]
    assert refs == [f"swap_hold_refund:{first}", f"swap_hold_refund:{second}"]


def test_a_reject_refund_made_but_reported_as_an_error_keeps_the_request_rejected(world):
    request_id = world.request_swap()
    with patch("services.credit_service.refund_credits", _refund_then_lose_the_reply(world)):
        res = _reject(world, request_id)

    assert res.status_code == 200
    assert world.swap_doc(request_id)["status"] == "rejected"
    assert world.balances["buyer"] == 10.0
    assert _reject(world, request_id).status_code == 400
    assert _cancel(world).status_code == 404
    assert world.balances["buyer"] == 10.0


def test_a_cancel_refund_made_but_reported_as_an_error_keeps_the_request_cancelled(world):
    request_id = world.request_swap()
    with patch("services.credit_service.refund_credits", _refund_then_lose_the_reply(world)):
        res = _cancel(world)

    assert res.status_code == 200
    assert world.swap_doc(request_id)["status"] == "cancelled"
    assert world.balances["buyer"] == 10.0
    assert _cancel(world).status_code == 404
    assert world.balances["buyer"] == 10.0


def _check_fails():
    return patch(
        "services.credit_service.credit_reference_applied",
        AsyncMock(side_effect=RuntimeError("db down")),
    )


def _after_grace():
    from services import credit_followup_service

    return datetime.now() + credit_followup_service.GRACE + timedelta(seconds=1)


def _finish_followups():
    from services import credit_followup_service

    return asyncio.run(credit_followup_service.run_credit_followups(_after_grace()))


@pytest.mark.parametrize("refund_lands", [True, False])
def test_an_unconfirmed_reject_refund_keeps_the_request_closed_and_refunds_once(world, refund_lands):
    """Neither the refund call nor the check could say whether the refund
    went through: the request stays rejected, so it can't be approved and
    paid for unfunded, and the scheduled job finishes the refund, once."""
    request_id = world.request_swap()
    failing = (
        _refund_then_lose_the_reply(world)
        if refund_lands
        else AsyncMock(side_effect=RuntimeError("db down"))
    )
    with patch("services.credit_service.refund_credits", failing), _check_fails():
        assert _reject(world, request_id).status_code == 200

    assert world.swap_doc(request_id)["status"] == "rejected"
    assert world.approve(request_id).status_code == 400
    assert world.confirm(request_id).status_code == 400
    assert _cancel(world).status_code == 404

    assert _finish_followups() == 1
    assert _finish_followups() == 0
    assert world.balances["buyer"] == 10.0
    assert world.balances["owner"] == 10.0
    assert len(world.refunds_to("buyer")) == 1


def test_an_unconfirmed_cancel_refund_keeps_the_request_closed_and_refunds_once(world):
    request_id = world.request_swap()
    with patch("services.credit_service.refund_credits", _refund_then_lose_the_reply(world)), _check_fails():
        assert _cancel(world).status_code == 200

    assert world.swap_doc(request_id)["status"] == "cancelled"
    assert world.approve(request_id).status_code == 400
    _finish_followups()
    assert world.balances["buyer"] == 10.0
    assert len(world.refunds_to("buyer")) == 1


@pytest.mark.parametrize("hold_lands", [True, False])
def test_an_unconfirmed_hold_is_given_back_only_if_it_was_taken(world, hold_lands):
    async def maybe_take_then_fail(**kwargs):
        if hold_lands:
            await world._deduct(**kwargs)
        raise RuntimeError("reply lost")

    with patch(
        "services.credit_service.deduct_credits", AsyncMock(side_effect=maybe_take_then_fail)
    ), _check_fails():
        res = world.call("POST", f"/swaps/items/{world.item_id}/request", "buyer")

    assert res.status_code == 500
    assert _requests(world) == []
    assert world.item_doc()["status"] == "available"

    _finish_followups()
    assert world.balances["buyer"] == 10.0
    assert len(world.refunds_to("buyer")) == (1 if hold_lands else 0)


def test_a_followup_that_fails_stays_for_the_next_run(world):
    request_id = world.request_swap()
    with patch("services.credit_service.refund_credits", AsyncMock(side_effect=RuntimeError("down"))), _check_fails():
        _reject(world, request_id)

    world.refund_mock.side_effect = RuntimeError("still down")
    with patch("services.credit_service.add_credits", AsyncMock(side_effect=RuntimeError("still down"))):
        assert _finish_followups() == 0
    assert world.swap_doc(request_id)["credit_due"]

    assert _finish_followups() == 1
    assert world.balances["buyer"] == 10.0


def test_an_unconfirmed_topup_records_a_followup_and_says_the_payment_went_through(client, mock_token):
    recorded = AsyncMock()
    with patch(
        "services.credit_service.add_credits", new_callable=AsyncMock, side_effect=RuntimeError("reply lost")
    ), _check_fails(), patch("services.credit_followup_service.record_add", recorded):
        res = _topup(client, mock_token)

    assert res.status_code == 500
    assert "payment went through" in res.json()["detail"]
    assert recorded.call_args.kwargs["reference_id"].startswith("topup:")
    assert recorded.call_args.kwargs["amount"] == 5.0


def test_a_failed_request_creation_ties_its_refund_to_the_request(world):
    with patch(
        "services.swap_service.create_swap_request", AsyncMock(side_effect=RuntimeError("db down"))
    ):
        with pytest.raises(RuntimeError):
            world.call("POST", f"/swaps/items/{world.item_id}/request", "buyer")

    ref = world.refund_mock.call_args.kwargs["reference_id"]
    assert ref.startswith("swap_hold_refund:")
    assert world.balances["buyer"] == 10.0


def test_the_scheduled_job_finishes_credit_followups(world):
    from services import scheduler

    request_id = world.request_swap()
    with patch("services.credit_service.refund_credits", AsyncMock(side_effect=RuntimeError("down"))), _check_fails():
        _reject(world, request_id)
    assert world.balances["buyer"] == 7.0

    asyncio.run(scheduler.run_scheduled_jobs(_after_grace()))

    assert world.balances["buyer"] == 10.0
    assert "credit_due" not in world.swap_doc(request_id)


def test_followups_failing_never_stops_the_rest_of_the_job(monkeypatch):
    from services import credit_followup_service, pickup_deadline_service, pickup_reminder_service, scheduler

    ran = []
    monkeypatch.setattr(pickup_reminder_service, "run_due_reminders", AsyncMock(side_effect=lambda now: ran.append("reminders")))
    monkeypatch.setattr(pickup_deadline_service, "run_pickup_deadlines", AsyncMock(side_effect=lambda now: ran.append("deadlines")))
    monkeypatch.setattr(pickup_deadline_service, "run_deadline_emails", AsyncMock(side_effect=lambda now: ran.append("emails")))
    monkeypatch.setattr(credit_followup_service, "run_credit_followups", AsyncMock(side_effect=RuntimeError("down")))

    asyncio.run(scheduler.run_scheduled_jobs())
    assert ran == ["reminders", "deadlines", "emails"]


# ---- the owed change is saved before it's tried ------------------------------------


def _subjects(mock):
    return [call.args[1] for call in mock.call_args_list]


def _queue_down(world):
    """The follow-up collection can't be written either."""
    return patch.object(
        world.db["credit_followups"],
        "find_one_and_update",
        AsyncMock(side_effect=RuntimeError("queue unavailable")),
    )


def test_a_reject_refund_is_finished_even_if_nothing_after_the_status_change_works(world):
    """Refund fails, the check fails and the follow-up collection is down:
    the refund owed was saved with the status change, so the job finishes it."""
    request_id = world.request_swap()
    with patch("services.credit_service.refund_credits", AsyncMock(side_effect=RuntimeError("down"))), _check_fails(), _queue_down(world):
        assert _reject(world, request_id).status_code == 200

    assert world.swap_doc(request_id)["credit_due"]["reference_id"] == f"swap_hold_refund:{request_id}"
    assert world.approve(request_id).status_code == 400
    _finish_followups()
    assert world.balances["buyer"] == 10.0
    assert len(world.refunds_to("buyer")) == 1


def test_a_cancel_refund_is_finished_even_if_nothing_after_the_status_change_works(world):
    request_id = world.request_swap()
    with patch("services.credit_service.refund_credits", AsyncMock(side_effect=RuntimeError("down"))), _check_fails(), _queue_down(world):
        assert _cancel(world).status_code == 200

    _finish_followups()
    assert world.balances["buyer"] == 10.0
    assert "credit_due" not in world.swap_doc(request_id)


def test_a_change_made_by_the_route_leaves_nothing_owed(world):
    first = world.request_swap()
    assert _reject(world, first).status_code == 200
    world.request_swap()
    assert _cancel(world).status_code == 200

    assert all("credit_due" not in d for d in world.db["swap_requests"].docs)
    assert world.db["credit_followups"].docs == []
    assert _finish_followups() == 0


def test_a_refund_that_certainly_failed_reopens_with_nothing_owed(world):
    request_id = world.request_swap()
    with patch("services.credit_service.refund_credits", AsyncMock(side_effect=RuntimeError("down"))):
        assert _reject(world, request_id).status_code == 500

    doc = world.swap_doc(request_id)
    assert doc["status"] == "pending" and "credit_due" not in doc
    assert _finish_followups() == 0
    assert world.balances["buyer"] == 7.0  # still held for the open request


def test_the_job_leaves_a_fresh_change_to_the_route(world):
    """Within the grace period the route may still be making the change."""
    from services import credit_followup_service

    request_id = world.request_swap()
    with patch("services.credit_service.refund_credits", AsyncMock(side_effect=RuntimeError("down"))), _check_fails():
        _reject(world, request_id)

    assert asyncio.run(credit_followup_service.run_credit_followups(datetime.now())) == 0
    assert world.swap_doc(request_id)["credit_due"]


def test_the_hold_is_not_taken_if_its_followup_cannot_be_saved(world):
    deduct = AsyncMock(side_effect=world._deduct)
    with patch("services.credit_service.deduct_credits", deduct), _queue_down(world):
        res = world.call("POST", f"/swaps/items/{world.item_id}/request", "buyer")

    assert res.status_code == 500
    deduct.assert_not_called()
    assert world.balances["buyer"] == 10.0
    assert world.item_doc()["status"] == "available"


def test_a_hold_whose_request_failed_and_refund_failed_is_given_back_by_the_job(world):
    with patch(
        "services.swap_service.create_swap_request", AsyncMock(side_effect=RuntimeError("db down"))
    ), patch("services.credit_service.refund_credits", AsyncMock(side_effect=RuntimeError("down"))):
        res = world.call("POST", f"/swaps/items/{world.item_id}/request", "buyer")

    assert res.status_code == 500
    assert "returned" in res.json()["detail"]
    assert world.balances["buyer"] == 7.0

    _finish_followups()
    assert world.balances["buyer"] == 10.0
    assert world.db["credit_followups"].docs == []


def test_a_hold_followup_left_behind_for_a_created_request_changes_nothing(world):
    from services import credit_followup_service

    with patch.object(credit_followup_service, "clear", AsyncMock()):
        request_id = world.request_swap()
    assert len(world.db["credit_followups"].docs) == 1

    _finish_followups()
    assert world.balances["buyer"] == 7.0
    assert world.swap_doc(request_id)["status"] == "pending"
    assert world.db["credit_followups"].docs == []


# ---- emails wait for the credits ---------------------------------------------------


def test_the_declined_email_waits_for_an_unconfirmed_refund(world, activity_email_mock):
    request_id = world.request_swap()
    activity_email_mock.reset_mock()
    with patch("services.credit_service.refund_credits", AsyncMock(side_effect=RuntimeError("down"))), _check_fails():
        _reject(world, request_id)

    assert not any("declined" in s for s in _subjects(activity_email_mock))

    _finish_followups()
    _finish_followups()
    assert sum("declined" in s for s in _subjects(activity_email_mock)) == 1


def test_the_credits_email_waits_for_an_unconfirmed_payout(world, activity_email_mock):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    activity_email_mock.reset_mock()
    with patch("services.credit_service.add_credits", AsyncMock(side_effect=RuntimeError("down"))), _check_fails():
        assert world.confirm(request_id).status_code == 200

    assert not any("You received" in s for s in _subjects(activity_email_mock))

    _finish_followups()
    _finish_followups()
    assert sum("You received" in s for s in _subjects(activity_email_mock)) == 1
    assert world.balances["owner"] == 13.0


def test_a_refund_made_by_the_route_is_emailed_once(world, activity_email_mock):
    request_id = world.request_swap()
    activity_email_mock.reset_mock()
    _reject(world, request_id)
    _finish_followups()
    assert sum("declined" in s for s in _subjects(activity_email_mock)) == 1


# ---- top-ups ------------------------------------------------------------------------


def test_a_paid_topup_whose_credits_failed_is_added_by_the_job(client, mock_token):
    from services import credit_followup_service

    db = FakeDB()
    db["users"].docs.append({"_id": ObjectId(), "id": "user123", "credits": 10.0})  # mock_user
    with patch("services.credit_followup_service.get_db", return_value=db):
        with patch(
            "services.credit_service.add_credits", new_callable=AsyncMock, side_effect=RuntimeError("down")
        ), patch(
            "services.credit_service.credit_reference_applied", new_callable=AsyncMock, return_value=False
        ):
            res = _topup(client, mock_token)
        assert res.status_code == 500
        assert "payment went through" in res.json()["detail"]
        assert len(db["credit_followups"].docs) == 1

        with patch.object(credit_service, "_get_db_optional", return_value=db), patch.object(
            credit_service, "get_db", return_value=db
        ):
            asyncio.run(credit_followup_service.run_credit_followups(_after_grace()))
            asyncio.run(credit_followup_service.run_credit_followups(_after_grace()))

    assert db["users"].docs[0]["credits"] == 15.0
    assert db["credit_followups"].docs == []


def test_a_topup_that_worked_leaves_no_followup(client, mock_token):
    db = FakeDB()
    with patch("services.credit_followup_service.get_db", return_value=db), patch(
        "services.credit_service.add_credits", new_callable=AsyncMock, return_value=15.0
    ):
        assert _topup(client, mock_token).status_code == 200
    assert db["credit_followups"].docs == []


# ---- a request whose save reported an error ----------------------------------------


def _save_then_lose_reply():
    from services import swap_service

    real_create = swap_service.create_swap_request

    async def save_then_raise(**kwargs):
        await real_create(**kwargs)
        raise RuntimeError("insert reply lost")

    return patch.object(swap_service, "create_swap_request", side_effect=save_then_raise)


def _lookup_fails():
    return patch(
        "routes.swap_routes.swap_service.get_swap_request",
        AsyncMock(side_effect=RuntimeError("db down")),
    )


def test_a_request_saved_but_reported_as_an_error_goes_ahead_with_its_hold(world):
    with _save_then_lose_reply():
        res = world.call("POST", f"/swaps/items/{world.item_id}/request", "buyer")

    assert res.status_code == 200
    assert len(_requests(world)) == 1
    assert world.balances["buyer"] == 7.0
    assert world.item_doc()["status"] == "pending"
    _finish_followups()
    assert world.balances["buyer"] == 7.0
    assert world.db["credit_followups"].docs == []


@pytest.mark.parametrize("saved", [True, False])
def test_an_unconfirmed_request_save_is_settled_by_the_job(world, saved):
    """Neither the save nor the lookup could say whether the request exists:
    the route keeps the hold and the reservation, and the job gives both back
    only if the request isn't there."""
    failing_save = (
        _save_then_lose_reply()
        if saved
        else patch("services.swap_service.create_swap_request", AsyncMock(side_effect=RuntimeError("down")))
    )
    with failing_save, _lookup_fails():
        res = world.call("POST", f"/swaps/items/{world.item_id}/request", "buyer")

    assert res.status_code == 500
    assert world.balances["buyer"] == 7.0
    assert world.item_doc()["status"] == "pending"

    _finish_followups()
    if saved:
        assert world.balances["buyer"] == 7.0
        assert world.item_doc()["status"] == "pending"
        assert len(_requests(world)) == 1
    else:
        assert world.balances["buyer"] == 10.0
        assert world.item_doc()["status"] == "available"
    assert world.db["credit_followups"].docs == []


def test_a_failed_request_and_refund_release_the_item_and_the_job_refunds(world):
    with patch(
        "services.swap_service.create_swap_request", AsyncMock(side_effect=RuntimeError("insert failed"))
    ), patch("services.credit_service.refund_credits", AsyncMock(side_effect=RuntimeError("refund failed"))):
        assert world.call("POST", f"/swaps/items/{world.item_id}/request", "buyer").status_code == 500

    assert world.item_doc()["status"] == "available"
    _finish_followups()
    assert world.balances["buyer"] == 10.0
    assert world.item_doc()["status"] == "available"


def test_the_job_never_releases_a_newer_buyers_reservation(world):
    """The failed request's item was released and reserved by someone else
    before the job ran: the job refunds the first buyer and leaves the new
    reservation alone."""
    with patch(
        "services.swap_service.create_swap_request", AsyncMock(side_effect=RuntimeError("insert failed"))
    ), patch("services.credit_service.refund_credits", AsyncMock(side_effect=RuntimeError("refund failed"))):
        world.call("POST", f"/swaps/items/{world.item_id}/request", "buyer")

    newer = world.request_swap(user="third")
    _finish_followups()

    assert world.balances["buyer"] == 10.0
    assert world.item_doc()["status"] == "pending"
    assert world.item_doc()["reserved_for_request_id"] == newer
