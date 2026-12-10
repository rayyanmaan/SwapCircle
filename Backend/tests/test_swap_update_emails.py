"""Swap update emails: the person who needs to know hears about each change
to their swap, once, after the change is saved."""

import asyncio
from datetime import datetime, timedelta

import pytest

from services import activity_emails
from services import scheduler
from services.pickup_deadline_service import run_deadline_emails, run_pickup_deadlines, to_iso
from tests.swap_world import SwapWorld

FOOTER = "You're getting this because you have a SwapCircle account."


@pytest.fixture
def world():
    with SwapWorld(item_credits=3.0) as w:
        yield w


def _emails(mock):
    """(to, subject, body) for each email dispatch_email was asked to send."""
    return [tuple(call.args) for call in mock.call_args_list]


def _requested(world, mock):
    request_id = world.request_swap()
    mock.reset_mock()
    return request_id


def _approved(world, mock):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    mock.reset_mock()
    return request_id


# ---- 1. request approved -------------------------------------------------------


def test_approved_email_text():
    subject, body = activity_emails.request_approved_email(
        "Owner", "Olive jacket", 3.0, "https://x/messages/c1"
    )
    assert subject == "Your request for Olive jacket was approved"
    assert "Owner approved your request for Olive jacket." in body
    assert "Your 3 credits are on hold until you tap Got it at pickup." in body
    assert "https://x/messages/c1" in body
    assert body.endswith(FOOTER)


def test_approving_emails_the_buyer_once(world, activity_email_mock):
    request_id = _requested(world, activity_email_mock)

    res = world.approve(request_id)

    assert res.status_code == 200
    [(to, subject, body)] = _emails(activity_email_mock)
    assert to == "buyer@example.com"
    assert subject == "Your request for Olive jacket was approved"
    assert f"/product/{world.item_id}" in body  # no conversation yet


def test_approved_email_links_to_the_conversation_when_there_is_one(world, activity_email_mock):
    res = world.call("POST", "/conversations", "buyer", json={"item_id": world.item_id})
    conversation_id = res.json()["id"]
    request_id = _requested(world, activity_email_mock)

    world.approve(request_id)

    [(_, _, body)] = _emails(activity_email_mock)
    assert f"/messages/{conversation_id}" in body
    assert "/product/" not in body


def test_approving_twice_emails_once(world, activity_email_mock):
    request_id = _requested(world, activity_email_mock)
    world.approve(request_id)

    assert world.approve(request_id).status_code == 400
    assert len(_emails(activity_email_mock)) == 1


def test_only_the_owner_can_approve_and_nobody_is_emailed_otherwise(world, activity_email_mock):
    request_id = _requested(world, activity_email_mock)

    assert world.approve(request_id, user="third").status_code == 403
    activity_email_mock.assert_not_called()


def test_a_failing_approved_email_does_not_change_the_response_or_swap(world, activity_email_mock):
    request_id = _requested(world, activity_email_mock)
    activity_email_mock.side_effect = OSError("SMTP down")

    res = world.approve(request_id)

    assert res.status_code == 200
    assert res.json()["status"] == "approved"
    assert world.swap_doc(request_id)["status"] == "approved"
    activity_email_mock.assert_called_once()


def test_a_failing_approval_notification_still_returns_success_and_emails(world, activity_email_mock):
    request_id = _requested(world, activity_email_mock)
    world.notify_mock.side_effect = RuntimeError("notification write failed")

    res = world.approve(request_id)

    assert res.status_code == 200
    assert world.swap_doc(request_id)["status"] == "approved"
    assert [e[1] for e in _emails(activity_email_mock)] == [
        "Your request for Olive jacket was approved"
    ]


# ---- 2. request declined -------------------------------------------------------


def _reject(world, request_id, user="owner"):
    return world.call(
        "POST", f"/swaps/items/{world.item_id}/requests/{request_id}/reject", user
    )


def test_declined_email_text():
    subject, body = activity_emails.request_declined_email("Owner", "Olive jacket", 3.0)
    assert subject == "Your request for Olive jacket was declined"
    assert "Owner declined your request for Olive jacket. Your 3 credits are back." in body
    assert "/profile?tab=history" in body
    assert body.endswith(FOOTER)


def test_declining_a_request_emails_the_buyer_once(world, activity_email_mock):
    request_id = _requested(world, activity_email_mock)

    assert _reject(world, request_id).status_code == 200
    assert _reject(world, request_id).status_code == 400

    [(to, subject, _)] = _emails(activity_email_mock)
    assert to == "buyer@example.com"
    assert subject == "Your request for Olive jacket was declined"


def test_someone_else_cannot_decline_and_nobody_is_emailed(world, activity_email_mock):
    request_id = _requested(world, activity_email_mock)

    assert _reject(world, request_id, user="buyer").status_code == 403
    activity_email_mock.assert_not_called()


def test_a_failed_refund_sends_no_declined_email(world, activity_email_mock):
    request_id = _requested(world, activity_email_mock)
    world.refund_mock.side_effect = RuntimeError("ledger down")

    assert _reject(world, request_id).status_code == 500
    assert world.swap_doc(request_id)["status"] == "pending"
    activity_email_mock.assert_not_called()


def test_a_failing_declined_email_does_not_change_the_response_or_swap(world, activity_email_mock):
    request_id = _requested(world, activity_email_mock)
    activity_email_mock.side_effect = OSError("SMTP down")

    res = _reject(world, request_id)

    assert res.status_code == 200
    assert world.swap_doc(request_id)["status"] == "rejected"
    assert world.balances["buyer"] == 10.0


def test_a_failing_decline_notification_still_returns_success_and_emails(world, activity_email_mock):
    request_id = _requested(world, activity_email_mock)
    world.notify_mock.side_effect = RuntimeError("notification write failed")

    res = _reject(world, request_id)

    assert res.status_code == 200
    assert world.swap_doc(request_id)["status"] == "rejected"
    assert world.balances["buyer"] == 10.0
    assert [e[1] for e in _emails(activity_email_mock)] == [
        "Your request for Olive jacket was declined"
    ]


# ---- 3. Got it, credits released -------------------------------------------------


def test_credits_released_email_text():
    subject, body = activity_emails.credits_released_email("Buyer", "Olive jacket", 3.0)
    assert subject == "You received 3 credits for Olive jacket"
    assert "Buyer tapped Got it for Olive jacket, so the 3 credits are now yours." in body
    assert "/profile?tab=history" in body
    one_subject, _ = activity_emails.credits_released_email("Buyer", "Tee", 1)
    assert one_subject == "You received 1 credit for Tee"


def test_got_it_emails_the_owner_once(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)

    assert world.confirm(request_id).status_code == 200
    assert world.confirm(request_id).status_code == 400

    [(to, subject, _)] = _emails(activity_email_mock)
    assert to == "owner@example.com"
    assert subject == "You received 3 credits for Olive jacket"


def test_only_the_buyer_can_confirm_and_nobody_is_emailed_otherwise(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)

    assert world.confirm(request_id, user="owner").status_code == 403
    assert world.confirm(request_id, user="third").status_code == 403
    activity_email_mock.assert_not_called()


def test_a_failed_payment_sends_no_credits_email(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    world.add_credits_mock.side_effect = RuntimeError("ledger down")

    assert world.confirm(request_id).status_code == 500
    assert world.swap_doc(request_id)["status"] == "approved"
    activity_email_mock.assert_not_called()


def test_a_failing_credits_email_does_not_change_the_response_or_swap(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    activity_email_mock.side_effect = OSError("SMTP down")

    res = world.confirm(request_id)

    assert res.status_code == 200
    assert world.swap_doc(request_id)["status"] == "completed"
    assert world.balances["owner"] == 13.0


# ---- 4. declined at pickup -------------------------------------------------------


def test_declined_at_pickup_email_text():
    subject, body = activity_emails.declined_at_pickup_email(
        "Buyer", "Olive jacket", "wrong size", "Sleeves too short"
    )
    assert subject == "Buyer declined Olive jacket at pickup"
    assert "Buyer declined Olive jacket at pickup. Reason: wrong size." in body
    assert '"Sleeves too short"' in body
    assert "Your item is listed again." in body
    assert "/profile?tab=history" in body
    _, no_note = activity_emails.declined_at_pickup_email("Buyer", "Tee", "not as pictured")
    assert '"' not in no_note


def test_declining_at_pickup_emails_the_owner_once_with_the_reason(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)

    assert world.decline(request_id, reason="damaged", note="Torn hem").status_code == 200
    assert world.decline(request_id).status_code == 400

    [(to, subject, body)] = _emails(activity_email_mock)
    assert to == "owner@example.com"
    assert subject == "Buyer declined Olive jacket at pickup"
    assert "Reason: stained or damaged." in body
    assert '"Torn hem"' in body


def test_a_decline_finished_by_a_retry_emails_once(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    world.refund_mock.side_effect = [RuntimeError("ledger down"), None]

    assert world.decline(request_id).status_code == 500
    activity_email_mock.assert_not_called()  # not settled yet

    assert world.decline(request_id).status_code == 200
    assert world.decline(request_id).status_code == 400
    assert [e[1] for e in _emails(activity_email_mock)] == ["Buyer declined Olive jacket at pickup"]


def test_only_the_buyer_can_decline_at_pickup_and_nobody_is_emailed_otherwise(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)

    assert world.decline(request_id, user="owner").status_code == 403
    assert world.decline(request_id, user="third").status_code == 403
    activity_email_mock.assert_not_called()


def test_a_failing_decline_email_does_not_change_the_response_or_swap(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    activity_email_mock.side_effect = OSError("SMTP down")

    res = world.decline(request_id)

    assert res.status_code == 200
    assert world.swap_doc(request_id)["status"] == "declined_at_pickup"
    assert world.swap_doc(request_id)["decline_settled"] is True
    assert world.balances["buyer"] == 10.0


# ---- 5. swap expired -----------------------------------------------------------


def _past_deadline(world, request_id):
    world.swap_doc(request_id)["pickup_by"] = to_iso(datetime.now() - timedelta(minutes=1))


def _run_deadlines(now=None):
    return asyncio.run(run_pickup_deadlines(now or datetime.now()))


def test_expired_email_text():
    subject, buyer_body = activity_emails.swap_expired_email("Olive jacket", False, 3.0)
    _, owner_body = activity_emails.swap_expired_email("Olive jacket", True)
    assert subject == "Your swap for Olive jacket expired"
    assert "Your 3 credits are back." in buyer_body
    assert "listed again" not in buyer_body
    assert "Your item is listed again." in owner_body
    assert "credits" not in owner_body
    assert "/profile?tab=history" in buyer_body and buyer_body.endswith(FOOTER)


def test_expiry_emails_buyer_and_owner_once(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _past_deadline(world, request_id)

    _run_deadlines()
    _run_deadlines()

    emails = _emails(activity_email_mock)
    assert sorted(e[0] for e in emails) == ["buyer@example.com", "owner@example.com"]
    assert {e[1] for e in emails} == {"Your swap for Olive jacket expired"}
    by_to = {e[0]: e[2] for e in emails}
    assert "Your 3 credits are back." in by_to["buyer@example.com"]
    assert "Your item is listed again." in by_to["owner@example.com"]


def test_two_deadline_runs_at_once_email_once(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _past_deadline(world, request_id)
    now = datetime.now()

    async def both():
        await asyncio.gather(run_pickup_deadlines(now), run_pickup_deadlines(now))

    asyncio.run(both())
    assert len(_emails(activity_email_mock)) == 2


def test_listing_swaps_runs_expiry_and_emails_once(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _past_deadline(world, request_id)

    world.call("GET", "/swaps/requests", "buyer")
    world.call("GET", "/swaps/history", "owner")

    assert len(_emails(activity_email_mock)) == 2


def test_an_expiry_whose_refund_failed_emails_when_it_settles(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _past_deadline(world, request_id)
    world.refund_mock.side_effect = [RuntimeError("ledger down"), None]

    _run_deadlines()
    activity_email_mock.assert_not_called()

    _run_deadlines()
    _run_deadlines()
    assert len(_emails(activity_email_mock)) == 2


def test_no_expired_email_before_the_deadline_or_with_an_agreed_pickup(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _run_deadlines()  # deadline not passed
    swap = world.swap_doc(request_id)
    swap["pickup_time"] = to_iso(datetime.now() - timedelta(days=2))
    _past_deadline(world, request_id)
    _run_deadlines()  # overdue agreed pickup: stays approved, no expiry

    assert world.swap_doc(request_id)["status"] == "approved"
    expired = [e for e in _emails(activity_email_mock) if "expired" in e[1]]
    assert expired == []


def test_a_failing_expired_email_still_settles_the_expiry(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _past_deadline(world, request_id)
    activity_email_mock.side_effect = OSError("SMTP down")

    _run_deadlines()

    swap = world.swap_doc(request_id)
    assert swap["status"] == "expired"
    assert swap["expiry_settled"] is True
    assert world.balances["buyer"] == 10.0
    assert world.item_doc()["status"] == "available"


# ---- 6. deadline tomorrow --------------------------------------------------------


def _deadline_in(world, request_id, delta, now):
    world.swap_doc(request_id)["pickup_by"] = to_iso(now + delta)


def _deadline_emails(mock):
    return [e for e in _emails(mock) if e[1].startswith("Agree a pickup")]


NOW = datetime(2026, 12, 14, 12, 0)


def test_deadline_email_text():
    subject, buyer_body = activity_emails.deadline_tomorrow_email(
        "Olive jacket", datetime(2026, 12, 15, 14, 0), False, 3.0
    )
    _, owner_body = activity_emails.deadline_tomorrow_email(
        "Olive jacket", datetime(2026, 12, 15, 14, 0), True
    )
    assert subject == "Agree a pickup for Olive jacket by tomorrow"
    assert "If you don't agree one by 2:00 PM on Tue 15 Dec" in buyer_body
    assert "the swap expires and your 3 credits come back." in buyer_body
    assert "the swap expires and your item is listed again." in owner_body
    assert "/profile?tab=swap-requests" in buyer_body and buyer_body.endswith(FOOTER)
    _, one = activity_emails.deadline_tomorrow_email("Tee", NOW, False, 1)
    assert "your 1 credit comes back" in one


def test_deadline_email_goes_to_both_once_when_under_a_day_away(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _deadline_in(world, request_id, timedelta(hours=20), NOW)

    assert asyncio.run(run_deadline_emails(NOW)) == [request_id]
    assert asyncio.run(run_deadline_emails(NOW)) == []
    asyncio.run(run_deadline_emails(NOW + timedelta(minutes=15)))

    emails = _deadline_emails(activity_email_mock)
    assert sorted(e[0] for e in emails) == ["buyer@example.com", "owner@example.com"]
    assert {e[1] for e in emails} == {"Agree a pickup for Olive jacket by tomorrow"}
    assert world.swap_doc(request_id)["deadline_email_sent_at"] == to_iso(NOW)


def test_running_the_scheduled_job_twice_sends_the_deadline_email_once(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _deadline_in(world, request_id, timedelta(hours=10), NOW)

    asyncio.run(scheduler.run_scheduled_jobs(NOW))
    asyncio.run(scheduler.run_scheduled_jobs(NOW + timedelta(minutes=15)))

    assert len(_deadline_emails(activity_email_mock)) == 2


def test_no_deadline_email_more_than_a_day_away(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _deadline_in(world, request_id, timedelta(hours=25), NOW)

    asyncio.run(run_deadline_emails(NOW))
    assert _deadline_emails(activity_email_mock) == []


def test_no_deadline_email_once_the_deadline_has_passed(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _deadline_in(world, request_id, timedelta(minutes=-1), NOW)

    asyncio.run(scheduler.run_scheduled_jobs(NOW))

    assert world.swap_doc(request_id)["status"] == "expired"
    assert _deadline_emails(activity_email_mock) == []
    assert len([e for e in _emails(activity_email_mock) if "expired" in e[1]]) == 2


def test_no_deadline_email_with_an_accepted_pickup(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _deadline_in(world, request_id, timedelta(hours=5), NOW)
    world.swap_doc(request_id)["pickup_time"] = to_iso(NOW + timedelta(hours=3))

    asyncio.run(run_deadline_emails(NOW))
    assert _deadline_emails(activity_email_mock) == []


@pytest.mark.parametrize("status", ["rejected", "cancelled", "completed", "declined_at_pickup", "expired", "pending"])
def test_swaps_not_waiting_for_a_pickup_never_get_the_deadline_email(world, activity_email_mock, status):
    request_id = _approved(world, activity_email_mock)
    swap = world.swap_doc(request_id)
    _deadline_in(world, request_id, timedelta(hours=5), NOW)
    swap["status"] = status

    asyncio.run(run_deadline_emails(NOW))
    assert _deadline_emails(activity_email_mock) == []


def test_a_failed_deadline_email_is_retried_for_that_person_only(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _deadline_in(world, request_id, timedelta(hours=20), NOW)

    def fail_owner(to, subject, body):
        if to == "owner@example.com":
            raise OSError("SMTP down")
        return {}

    activity_email_mock.side_effect = fail_owner
    assert asyncio.run(run_deadline_emails(NOW)) == []
    assert "deadline_email_sent_at" not in world.swap_doc(request_id)

    activity_email_mock.side_effect = None
    later = NOW + timedelta(minutes=15)
    assert asyncio.run(run_deadline_emails(later)) == [request_id]
    asyncio.run(run_deadline_emails(later + timedelta(minutes=15)))

    to = [e[0] for e in _deadline_emails(activity_email_mock)]
    assert to.count("buyer@example.com") == 1
    assert to.count("owner@example.com") == 2  # the failed try, then the retry


def test_a_pickup_accepted_while_the_job_runs_gets_no_deadline_email(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _deadline_in(world, request_id, timedelta(hours=20), NOW)
    swaps = world.db["swap_requests"]
    real_update = swaps.update_one

    async def accept_first(query, update, *args, **kwargs):
        if any(k.startswith("deadline_emails.") for k in update.get("$set", {})):
            # A pickup is accepted just before the first claim.
            world.swap_doc(request_id)["pickup_time"] = to_iso(NOW + timedelta(hours=3))
        return await real_update(query, update, *args, **kwargs)

    swaps.update_one = accept_first
    asyncio.run(run_deadline_emails(NOW))
    assert _deadline_emails(activity_email_mock) == []


def test_a_new_deadline_read_mid_run_is_not_emailed_for_the_old_one(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _deadline_in(world, request_id, timedelta(hours=20), NOW)
    swaps = world.db["swap_requests"]
    real_update = swaps.update_one

    async def move_deadline(query, update, *args, **kwargs):
        if any(k.startswith("deadline_emails.") for k in update.get("$set", {})):
            world.swap_doc(request_id)["pickup_by"] = to_iso(NOW + timedelta(days=2))
        return await real_update(query, update, *args, **kwargs)

    swaps.update_one = move_deadline
    asyncio.run(run_deadline_emails(NOW))
    assert _deadline_emails(activity_email_mock) == []


def test_two_deadline_email_runs_at_once_email_each_person_once(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _deadline_in(world, request_id, timedelta(hours=20), NOW)

    async def both():
        await asyncio.gather(run_deadline_emails(NOW), run_deadline_emails(NOW))

    asyncio.run(both())
    assert sorted(e[0] for e in _deadline_emails(activity_email_mock)) == [
        "buyer@example.com",
        "owner@example.com",
    ]


def test_deadline_emails_failing_never_stops_the_rest_of_the_job(world, activity_email_mock, monkeypatch):
    from unittest.mock import AsyncMock

    monkeypatch.setattr(
        "services.pickup_deadline_service.run_deadline_emails",
        AsyncMock(side_effect=RuntimeError("boom")),
    )
    request_id = _approved(world, activity_email_mock)
    _deadline_in(world, request_id, timedelta(minutes=-1), NOW)

    asyncio.run(scheduler.run_scheduled_jobs(NOW))
    assert world.swap_doc(request_id)["status"] == "expired"


@pytest.mark.parametrize("error", [asyncio.CancelledError(), KeyboardInterrupt()])
def test_a_run_stopped_mid_send_is_finished_by_a_later_run(world, activity_email_mock, error):
    """The run stops after claiming the buyer's email, before it is sent. The
    claim must not count as a delivery: the next run (15 minutes later) emails
    the buyer, and the owner, and only then marks the swap done."""
    request_id = _approved(world, activity_email_mock)
    _deadline_in(world, request_id, timedelta(hours=20), NOW)
    activity_email_mock.side_effect = error

    with pytest.raises(type(error)):
        asyncio.run(run_deadline_emails(NOW))
    swap = world.swap_doc(request_id)
    assert "sent_at" not in swap["deadline_emails"]["buyer"]
    assert "deadline_email_sent_at" not in swap

    activity_email_mock.side_effect = None
    activity_email_mock.reset_mock()
    later = NOW + timedelta(minutes=15)
    assert asyncio.run(run_deadline_emails(later)) == [request_id]
    assert sorted(e[0] for e in _deadline_emails(activity_email_mock)) == [
        "buyer@example.com",
        "owner@example.com",
    ]
    asyncio.run(run_deadline_emails(later + timedelta(minutes=15)))
    assert len(_deadline_emails(activity_email_mock)) == 2


def test_a_fresh_claim_from_another_run_is_left_alone(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _deadline_in(world, request_id, timedelta(hours=20), NOW)
    # Another run claimed the buyer's email a minute ago and is still sending.
    world.swap_doc(request_id)["deadline_emails"] = {
        "buyer": {"claimed_at": to_iso(NOW - timedelta(minutes=1))}
    }

    assert asyncio.run(run_deadline_emails(NOW)) == []
    assert [e[0] for e in _deadline_emails(activity_email_mock)] == ["owner@example.com"]
    assert "deadline_email_sent_at" not in world.swap_doc(request_id)


def test_a_stale_claim_is_taken_over(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _deadline_in(world, request_id, timedelta(hours=20), NOW)
    world.swap_doc(request_id)["deadline_emails"] = {
        "buyer": {"claimed_at": to_iso(NOW - timedelta(minutes=11))}
    }

    assert asyncio.run(run_deadline_emails(NOW)) == [request_id]
    assert sorted(e[0] for e in _deadline_emails(activity_email_mock)) == [
        "buyer@example.com",
        "owner@example.com",
    ]


# ---- expiry emails never hold up a page ------------------------------------------


def test_deferred_expiry_emails_are_handed_off_not_sent_inline(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _past_deadline(world, request_id)
    deferred = []

    asyncio.run(run_pickup_deadlines(datetime.now(), defer=lambda f, **kw: deferred.append((f, kw))))

    assert world.swap_doc(request_id)["expiry_settled"] is True
    activity_email_mock.assert_not_called()  # nothing sent while the page waits
    assert len(deferred) == 2

    async def send_all():
        for func, kwargs in deferred:
            await func(**kwargs)

    asyncio.run(send_all())
    assert sorted(e[0] for e in _emails(activity_email_mock)) == [
        "buyer@example.com",
        "owner@example.com",
    ]


@pytest.mark.parametrize("path,user", [("/swaps/requests", "buyer"), ("/swaps/history", "owner")])
def test_listing_swaps_hands_expiry_emails_to_background_tasks(world, path, user, monkeypatch):
    from unittest.mock import AsyncMock

    run = AsyncMock(return_value={"expired": [], "overdue": []})
    monkeypatch.setattr("services.pickup_deadline_service.run_pickup_deadlines", run)

    assert world.call("GET", path, user).status_code == 200
    defer = run.await_args.kwargs["defer"]
    assert defer is not None and defer.__name__ == "add_task"


def test_the_scheduled_job_still_sends_expiry_emails_itself(world, activity_email_mock):
    request_id = _approved(world, activity_email_mock)
    _past_deadline(world, request_id)

    asyncio.run(scheduler.run_scheduled_jobs(datetime.now()))

    assert len([e for e in _emails(activity_email_mock) if "expired" in e[1]]) == 2


def test_run_in_background_sends_after_the_caller_returns(activity_email_mock):
    async def caller():
        activity_emails.run_in_background(
            activity_emails.send_swap_expired_email,
            recipient_id="x", item_title="Tee", is_owner=True,
        )
        assert activity_email_mock.call_count == 0  # not sent inline
        while activity_emails._background_tasks:
            await asyncio.sleep(0.01)

    from unittest.mock import patch, AsyncMock
    with patch("services.activity_emails.user_service.get_user_by_id",
               AsyncMock(return_value={"email": "x@example.com"})):
        asyncio.run(caller())
    assert [e[1] for e in _emails(activity_email_mock)] == ["Your swap for Tee expired"]
