"""Swap update emails: the person who needs to know hears about each change
to their swap, once, after the change is saved."""

import asyncio
from datetime import datetime, timedelta

import pytest

from services import activity_emails
from services.pickup_deadline_service import run_pickup_deadlines, to_iso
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
