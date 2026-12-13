"""Activity emails: new swap requests and new messages, sent in the background."""

import asyncio

import pytest

from services import activity_emails
from tests.swap_world import SwapWorld

FOOTER = "You're getting this because you have a SwapCircle account."


@pytest.fixture
def world():
    with SwapWorld(item_credits=3.0) as w:
        yield w


def _emails(mock):
    """(to, subject, body) for each email dispatch_email was asked to send."""
    return [tuple(call.args) for call in mock.call_args_list]


# ---- the email text ---------------------------------------------------------------


def test_new_request_email_text():
    subject, body = activity_emails.new_request_email("Alice Chen", "Olive jacket", 3.0)

    assert subject == "Alice Chen wants your Olive jacket"
    assert body.startswith(
        "Alice Chen requested your Olive jacket for 3 credits. "
        "Open SwapCircle to approve or decline.\n"
    )
    assert "/profile?tab=swap-requests" in body
    assert body.endswith(FOOTER)


def test_one_credit_reads_naturally():
    _, body = activity_emails.new_request_email("Alice", "Tee", 1)
    assert "for 1 credit." in body


def test_new_message_email_text_and_excerpt():
    long_message = "a" * 200
    subject, body = activity_emails.new_message_email(
        "Bob Patel", "Olive jacket", long_message, "conv123"
    )

    assert subject == "New message about Olive jacket"
    assert body.startswith("Bob Patel sent you a message about Olive jacket.\n")
    assert f'"{"a" * 140}..."' in body
    assert "a" * 141 not in body
    assert "/messages/conv123" in body
    assert body.endswith(FOOTER)


def test_short_messages_are_quoted_whole():
    _, body = activity_emails.new_message_email("Bob", "Tee", "Still available?", "c1")
    assert '"Still available?"' in body


def test_links_use_the_frontend_url(monkeypatch):
    monkeypatch.setattr(activity_emails.settings, "frontend_url", "https://swapcircle.example")
    _, request_body = activity_emails.new_request_email("A", "Tee", 2)
    _, message_body = activity_emails.new_message_email("A", "Tee", "hi", "c1")
    assert "https://swapcircle.example/profile?tab=swap-requests" in request_body
    assert "https://swapcircle.example/messages/c1" in message_body


def test_a_failing_send_is_logged_not_raised(activity_email_mock, caplog):
    activity_email_mock.side_effect = OSError("SMTP down")

    sent = asyncio.run(activity_emails._send("a@example.com", "Subject", "Body"))

    assert sent is False
    assert "SMTP down" in caplog.text


def test_no_address_means_no_email(activity_email_mock):
    assert asyncio.run(activity_emails._send(None, "Subject", "Body")) is False
    activity_email_mock.assert_not_called()


# ---- new swap request -------------------------------------------------------------


def test_a_new_request_emails_the_owner_once(world, activity_email_mock):
    world.request_swap()

    assert _emails(activity_email_mock) == [
        (
            "owner@example.com",
            "Buyer wants your Olive jacket",
            activity_emails.new_request_email("Buyer", "Olive jacket", 3.0)[1],
        )
    ]


def test_a_failed_request_sends_no_email(world, activity_email_mock):
    world.balances["buyer"] = 1.0  # can't afford 3 credits

    res = world.call("POST", f"/swaps/items/{world.item_id}/request", "buyer")

    assert res.status_code == 400
    assert world.db["swap_requests"].docs == []
    activity_email_mock.assert_not_called()


def test_a_failing_email_does_not_change_the_request_response(world, activity_email_mock):
    activity_email_mock.side_effect = OSError("SMTP down")

    res = world.call("POST", f"/swaps/items/{world.item_id}/request", "buyer")

    assert res.status_code == 200
    assert res.json()["status"] == "requested"
    assert world.balances["buyer"] == 7.0
    activity_email_mock.assert_called_once()


def test_a_failing_notification_does_not_fail_the_request(world, activity_email_mock):
    world.notify_mock.side_effect = RuntimeError("notifications down")

    res = world.call("POST", f"/swaps/items/{world.item_id}/request", "buyer")

    assert res.status_code == 200
    activity_email_mock.assert_called_once()


def test_approving_and_completing_send_no_new_request_emails(world, activity_email_mock):
    # Approving and Got it send swap update emails (test_swap_update_emails.py),
    # never another new-request email.
    request_id = world.request_swap()
    activity_email_mock.reset_mock()

    world.approve(request_id)
    world.confirm(request_id)

    subjects = [call.args[1] for call in activity_email_mock.call_args_list]
    assert not any("wants your" in s for s in subjects)


# ---- new messages ------------------------------------------------------------------


def _conversation(world, user="buyer"):
    res = world.call("POST", "/conversations", user, json={"item_id": world.item_id})
    assert res.status_code == 200, res.text
    return res.json()["id"]


def _send(world, conversation_id, body, user="buyer", client_message_id=None):
    payload = {"body": body}
    if client_message_id:
        payload["client_message_id"] = client_message_id
    return world.call(
        "POST", f"/conversations/{conversation_id}/messages", user, json=payload
    )


def test_a_message_emails_the_recipient_with_a_link(world, activity_email_mock):
    conversation_id = _conversation(world)

    _send(world, conversation_id, "Is it still available?")

    [(to, subject, body)] = _emails(activity_email_mock)
    assert to == "owner@example.com"
    assert subject == "New message about Olive jacket"
    assert "Buyer sent you a message about Olive jacket." in body
    assert '"Is it still available?"' in body
    assert f"/messages/{conversation_id}" in body


def test_ten_messages_in_a_row_send_one_email(world, activity_email_mock):
    conversation_id = _conversation(world)

    for i in range(10):
        assert _send(world, conversation_id, f"Message {i}").status_code == 201

    assert [e[0] for e in _emails(activity_email_mock)] == ["owner@example.com"]


def test_each_recipient_has_their_own_hourly_limit(world, activity_email_mock):
    conversation_id = _conversation(world)
    _send(world, conversation_id, "Hi")
    _send(world, conversation_id, "Hello!", user="owner")
    _send(world, conversation_id, "Can I pick it up?")
    _send(world, conversation_id, "Sure", user="owner")

    assert [e[0] for e in _emails(activity_email_mock)] == [
        "owner@example.com",
        "buyer@example.com",
    ]


def test_another_email_goes_out_after_an_hour(world, activity_email_mock):
    conversation_id = _conversation(world)
    _send(world, conversation_id, "Hi")
    doc = world.db["conversations"].docs[0]
    doc["last_emailed_at"]["owner"] = "2026-01-01T00:00:00.000000"

    _send(world, conversation_id, "Are you there?")

    assert len(_emails(activity_email_mock)) == 2


def test_each_conversation_has_its_own_hourly_limit(world, activity_email_mock):
    from bson import ObjectId

    oid = ObjectId()
    world.db["items"].docs.append(
        {"_id": oid, "title": "Denim skirt", "owner_id": "owner", "status": "available"}
    )
    jacket = _conversation(world)
    skirt = world.call("POST", "/conversations", "buyer", json={"item_id": str(oid)}).json()["id"]

    _send(world, jacket, "About the jacket")
    _send(world, skirt, "About the skirt")

    subjects = [e[1] for e in _emails(activity_email_mock)]
    assert subjects == ["New message about Olive jacket", "New message about Denim skirt"]


def test_a_retried_send_does_not_email_again(world, activity_email_mock):
    conversation_id = _conversation(world)
    world.db["conversations"].docs[0]["last_emailed_at"] = {}
    _send(world, conversation_id, "Hello", client_message_id="c-1")
    # Pretend the hour has passed, so only the retry check can stop a second email
    world.db["conversations"].docs[0]["last_emailed_at"]["owner"] = "2026-01-01T00:00:00"

    _send(world, conversation_id, "Hello", client_message_id="c-1")

    assert len(_emails(activity_email_mock)) == 1


def test_a_failing_email_does_not_change_the_send_response(world, activity_email_mock):
    conversation_id = _conversation(world)
    activity_email_mock.side_effect = OSError("SMTP down")

    res = _send(world, conversation_id, "Hello")

    assert res.status_code == 201
    assert res.json()["body"] == "Hello"
    assert len(world.db["messages"].docs) == 1


def test_a_message_about_a_deleted_item_still_emails(world, activity_email_mock):
    conversation_id = _conversation(world)
    world.db["items"].docs.clear()

    _send(world, conversation_id, "Oh, it's gone")

    [(_, subject, _)] = _emails(activity_email_mock)
    assert subject == "New message about an item"


def test_new_messages_create_no_in_app_notifications(world, activity_email_mock):
    conversation_id = _conversation(world)
    _send(world, conversation_id, "Hello")
    world.notify_mock.assert_not_awaited()


# ---- the hourly slot itself ---------------------------------------------------------


def test_the_hourly_slot_can_only_be_claimed_once(world):
    from services import conversation_service

    conversation_id = _conversation(world)

    async def claim():
        return await conversation_service.claim_email_slot(
            conversation_id,
            "owner",
            now="2026-12-12T10:00:00.000000",
            not_since="2026-12-12T09:00:00.000000",
        )

    assert asyncio.run(claim()) is True
    assert asyncio.run(claim()) is False


def test_nothing_is_sent_for_real_in_tests(activity_email_mock):
    """The shared fixture replaces dispatch_email for every test."""
    assert activity_emails.dispatch_email is activity_email_mock
