"""Pickup card: suggesting, accepting and replacing a pickup inside the chat."""

import asyncio
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

from services.pickup_deadline_service import run_pickup_deadlines, to_iso
from services.pickup_service import format_pickup_time
from tests.swap_world import SwapWorld


@pytest.fixture
def world():
    with SwapWorld(item_credits=3.0) as w:
        yield w


def _conversation(world, user="buyer"):
    res = world.call("POST", "/conversations", user, json={"item_id": world.item_id})
    assert res.status_code == 200, res.text
    return res.json()["id"]


def _approved(world):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    return request_id


def _approved_at(world, request_id):
    return datetime.fromisoformat(world.swap_doc(request_id)["approved_at"])


def _at(days=1, hour=14):
    """A whole-minute time `days` from now at `hour`:00."""
    base = datetime.now() + timedelta(days=days)
    return base.replace(hour=hour, minute=0, second=0, microsecond=0)


def _suggest(world, conversation_id, when, user="buyer", spot="Library entrance", **extra):
    body = {"time": when.strftime("%Y-%m-%dT%H:%M"), "spot": spot, **extra}
    return world.call("POST", f"/conversations/{conversation_id}/pickup", user, json=body)


def _accept(world, conversation_id, message_id, user="owner"):
    return world.call(
        "POST", f"/conversations/{conversation_id}/pickup/{message_id}/accept", user
    )


def _card(world, message_id):
    return next(m for m in world.db["messages"].docs if str(m["_id"]) == message_id)


def _notifications(world, event_type):
    return [
        c.kwargs
        for c in world.notify_mock.call_args_list
        if c.kwargs.get("event_type") == event_type
    ]


@pytest.fixture
def setup(world):
    request_id = _approved(world)
    conversation_id = _conversation(world)
    return world, request_id, conversation_id


# ---- suggesting ---------------------------------------------------------------------


@pytest.mark.parametrize("user", ["buyer", "owner"])
def test_either_person_can_suggest_a_pickup(setup, user):
    world, request_id, conversation_id = setup
    when = _at(2)

    res = _suggest(world, conversation_id, when, user=user, note=" by the front desk ")

    assert res.status_code == 201, res.text
    card = res.json()
    assert card["type"] == "pickup_proposal"
    assert card["body"] == f"Pickup: {format_pickup_time(when)}, Library entrance"
    assert card["pickup"]["time"] == to_iso(when)
    assert card["pickup"]["spot"] == "Library entrance"
    assert card["pickup"]["note"] == "by the front desk"
    assert card["pickup"]["status"] == "suggested"
    assert card["pickup"]["proposed_by"] == user
    assert world.swap_doc(request_id)["open_pickup_proposal"] == {
        "message_id": card["id"],
        "proposed_by": user,
    }


def test_card_text_reads_like_the_prd():
    assert format_pickup_time(datetime(2027, 1, 14, 14, 0)) == "Thu 14 Jan, 2:00 PM"
    assert format_pickup_time(datetime(2027, 1, 14, 0, 5)) == "Thu 14 Jan, 12:05 AM"
    assert format_pickup_time(datetime(2027, 1, 14, 12, 30)) == "Thu 14 Jan, 12:30 PM"


def test_a_time_in_the_past_is_rejected(setup):
    world, _, conversation_id = setup
    res = _suggest(world, conversation_id, datetime.now() - timedelta(hours=1))
    assert res.status_code == 400
    assert res.json()["detail"] == "Pick a time in the future."


def test_a_time_more_than_7_days_after_approval_is_rejected(setup):
    world, request_id, conversation_id = setup
    too_late = _approved_at(world, request_id) + timedelta(days=7, minutes=1)

    res = _suggest(world, conversation_id, too_late)

    assert res.status_code == 400
    assert res.json()["detail"] == "Pick a time within 7 days of approval."


def test_a_time_exactly_7_days_after_approval_is_allowed(setup):
    world, request_id, conversation_id = setup
    latest = _approved_at(world, request_id).replace(second=0, microsecond=0) + timedelta(days=7)
    assert _suggest(world, conversation_id, latest).status_code == 201


def test_a_spot_must_come_from_the_list(setup):
    world, _, conversation_id = setup
    res = _suggest(world, conversation_id, _at(1), spot="My dorm room")
    assert res.status_code == 400
    assert res.json()["detail"] == "Pick a spot from the list."


def test_the_note_is_at_most_140_characters(setup):
    world, _, conversation_id = setup
    assert _suggest(world, conversation_id, _at(1), note="x" * 141).status_code == 422
    assert _suggest(world, conversation_id, _at(1), note="x" * 140).status_code == 201


def test_a_bad_time_is_rejected(setup):
    world, _, conversation_id = setup
    res = world.call(
        "POST",
        f"/conversations/{conversation_id}/pickup",
        "buyer",
        json={"time": "tomorrow", "spot": "Library entrance"},
    )
    assert res.status_code == 422


@pytest.mark.parametrize("ending", [None, "pending", "completed", "declined"])
def test_suggesting_needs_an_approved_swap(world, ending):
    conversation_id = _conversation(world)
    if ending:
        request_id = world.request_swap()
        if ending != "pending":
            assert world.approve(request_id).status_code == 200
            res = world.confirm(request_id) if ending == "completed" else world.decline(request_id)
            assert res.status_code == 200

    res = _suggest(world, conversation_id, _at(1))

    assert res.status_code == 400
    assert "approved swap" in res.json()["detail"]


def test_an_expired_swap_gets_no_pickup(setup):
    world, request_id, conversation_id = setup
    world.swap_doc(request_id)["pickup_by"] = to_iso(datetime.now() - timedelta(minutes=1))

    res = _suggest(world, conversation_id, _at(1))

    assert res.status_code == 400
    assert world.swap_doc(request_id)["status"] == "expired"


def test_only_the_two_people_can_suggest(setup):
    world, _, conversation_id = setup
    assert _suggest(world, conversation_id, _at(1), user="third").status_code == 404
    assert _suggest(world, conversation_id, _at(1), user=None).status_code == 401


def test_a_retried_suggestion_is_stored_once(setup):
    world, _, conversation_id = setup
    first = _suggest(world, conversation_id, _at(1), client_message_id="pick-1")
    again = _suggest(world, conversation_id, _at(1), client_message_id="pick-1")

    assert first.status_code == again.status_code == 201
    assert first.json()["id"] == again.json()["id"]
    assert len(world.db["messages"].docs) == 1
    assert len(_notifications(world, "pickup_suggested")) == 1


def test_a_date_without_a_time_is_rejected(setup):
    world, _, conversation_id = setup
    day = _at(1).strftime("%Y-%m-%d")
    for value in (day, f"{day}T14"):
        res = world.call(
            "POST",
            f"/conversations/{conversation_id}/pickup",
            "buyer",
            json={"time": value, "spot": "Library entrance"},
        )
        assert res.status_code == 422, value
    assert world.db["messages"].docs == []


def test_a_retry_key_from_a_text_message_is_refused(setup):
    world, request_id, conversation_id = setup
    text = world.call(
        "POST",
        f"/conversations/{conversation_id}/messages",
        "buyer",
        json={"body": "Hello", "client_message_id": "key-1"},
    )
    assert text.status_code == 201

    res = _suggest(world, conversation_id, _at(1), client_message_id="key-1")

    assert res.status_code == 409
    assert len(world.db["messages"].docs) == 1
    assert "open_pickup_proposal" not in world.swap_doc(request_id)


def test_a_text_message_cannot_reuse_a_pickup_retry_key(setup):
    world, _, conversation_id = setup
    assert _suggest(world, conversation_id, _at(1), client_message_id="key-1").status_code == 201

    res = world.call(
        "POST",
        f"/conversations/{conversation_id}/messages",
        "buyer",
        json={"body": "Hello", "client_message_id": "key-1"},
    )

    assert res.status_code == 409
    assert len(world.db["messages"].docs) == 1


def test_a_retry_key_belongs_to_the_person_who_sent_it(setup):
    world, request_id, conversation_id = setup
    mine = _suggest(world, conversation_id, _at(1), client_message_id="key-1").json()

    res = _suggest(world, conversation_id, _at(2), user="owner", client_message_id="key-1")

    assert res.status_code == 409
    assert world.swap_doc(request_id)["open_pickup_proposal"]["message_id"] == mine["id"]


def test_a_failed_replacement_keeps_the_previous_suggestion(setup):
    world, request_id, conversation_id = setup
    from services import conversation_service

    first = _suggest(world, conversation_id, _at(1)).json()
    with patch.object(
        conversation_service, "send_message", side_effect=RuntimeError("insert failed")
    ):
        assert _suggest(world, conversation_id, _at(2), user="owner").status_code == 500

    assert world.swap_doc(request_id)["open_pickup_proposal"]["message_id"] == first["id"]
    assert _card(world, first["id"])["pickup"]["status"] == "suggested"
    assert _accept(world, conversation_id, first["id"]).status_code == 200


def test_a_suggestion_stored_before_a_failure_is_finished_by_its_retry(setup):
    """The card is stored but the swap update fails: the previous suggestion
    stays open, and retrying with the same key makes the new one open."""
    world, request_id, conversation_id = setup
    from services import swap_service

    first = _suggest(world, conversation_id, _at(1)).json()
    with patch.object(
        swap_service, "update_swap_request_where", side_effect=RuntimeError("write failed")
    ):
        failed = _suggest(world, conversation_id, _at(2), user="owner", client_message_id="key-2")
    assert failed.status_code == 500
    assert world.swap_doc(request_id)["open_pickup_proposal"]["message_id"] == first["id"]
    assert _card(world, first["id"])["pickup"]["status"] == "suggested"

    retry = _suggest(world, conversation_id, _at(2), user="owner", client_message_id="key-2")

    assert retry.status_code == 201
    second_id = retry.json()["id"]
    assert len(world.db["messages"].docs) == 2
    assert world.swap_doc(request_id)["open_pickup_proposal"]["message_id"] == second_id
    assert _card(world, first["id"])["pickup"]["status"] == "replaced"
    assert _accept(world, conversation_id, second_id, user="buyer").status_code == 200


def test_a_late_retry_does_not_replace_a_newer_suggestion(setup):
    """A card stored before a failure, retried only after the other person
    suggested again: the newer suggestion stays open."""
    world, request_id, conversation_id = setup
    from services import swap_service

    with patch.object(
        swap_service, "update_swap_request_where", side_effect=RuntimeError("write failed")
    ):
        assert _suggest(world, conversation_id, _at(1), client_message_id="key-1").status_code == 500
    stuck = world.db["messages"].docs[0]
    stuck["created_at"] = to_iso(datetime.now() - timedelta(minutes=5))
    newer = _suggest(world, conversation_id, _at(2), user="owner").json()

    retry = _suggest(world, conversation_id, _at(1), client_message_id="key-1")

    assert retry.status_code == 201
    assert retry.json()["pickup"]["status"] == "replaced"
    assert world.swap_doc(request_id)["open_pickup_proposal"]["message_id"] == newer["id"]
    assert _accept(world, conversation_id, newer["id"], user="buyer").status_code == 200


def test_a_suggestion_that_loses_the_swap_is_not_left_open(setup):
    """The swap ends between the checks and the save: the stored card is
    marked replaced and nothing is open."""
    world, request_id, conversation_id = setup
    from services import pickup_service

    async def swap_ended(*args, **kwargs):
        return False, None

    with patch.object(pickup_service, "_take_open_slot", side_effect=swap_ended):
        res = _suggest(world, conversation_id, _at(1))

    assert res.status_code == 400
    assert [m["pickup"]["status"] for m in world.db["messages"].docs] == ["replaced"]
    assert "open_pickup_proposal" not in world.swap_doc(request_id)


# ---- the card is a message --------------------------------------------------------------


def test_a_card_updates_the_preview_and_unread_count(setup, activity_email_mock):
    world, _, conversation_id = setup
    activity_email_mock.reset_mock()  # the request's own email
    card = _suggest(world, conversation_id, _at(1)).json()

    (row,) = world.call("GET", "/conversations", "owner").json()
    assert row["last_message_preview"] == card["body"][:80]
    assert row["unread_count"] == 1
    # The new-message email covers it
    assert activity_email_mock.call_count == 1
    assert activity_email_mock.call_args.args[1] == "New message about Olive jacket"


def test_the_other_person_is_notified_of_a_suggestion(setup):
    world, request_id, conversation_id = setup
    when = _at(1)
    _suggest(world, conversation_id, when)

    (sent,) = _notifications(world, "pickup_suggested")
    assert sent["user_id"] == "owner"
    assert sent["request_id"] == request_id
    assert sent["metadata"]["conversation_id"] == conversation_id
    assert sent["message"] == (
        f"Buyer suggested a pickup for Olive jacket: {format_pickup_time(when)}, Library entrance."
    )


def test_the_conversation_carries_the_swap(setup):
    world, request_id, conversation_id = setup
    swap = world.call("GET", f"/conversations/{conversation_id}", "owner").json()["swap"]

    assert swap["id"] == request_id
    assert swap["status"] == "approved"
    assert swap["latest_pickup_time"] == to_iso(_approved_at(world, request_id) + timedelta(days=7))


def test_a_conversation_without_a_swap_has_none(world):
    conversation_id = _conversation(world)
    assert world.call("GET", f"/conversations/{conversation_id}", "buyer").json()["swap"] is None


# ---- accepting -------------------------------------------------------------------------


def test_only_the_other_person_can_accept(setup):
    world, _, conversation_id = setup
    card = _suggest(world, conversation_id, _at(1)).json()

    assert _accept(world, conversation_id, card["id"], user="buyer").status_code == 403
    assert _accept(world, conversation_id, card["id"], user="third").status_code == 404
    assert _accept(world, conversation_id, card["id"], user="owner").status_code == 200


def test_accepting_saves_the_pickup_on_the_swap(setup):
    world, request_id, conversation_id = setup
    when = _at(2)
    card = _suggest(world, conversation_id, when, note="by the front desk").json()

    res = _accept(world, conversation_id, card["id"])

    assert res.status_code == 200, res.text
    doc = world.swap_doc(request_id)
    assert doc["status"] == "approved"
    assert doc["pickup_time"] == to_iso(when)
    assert doc["pickup_spot"] == "Library entrance"
    assert doc["pickup_note"] == "by the front desk"
    assert doc["pickup_by"] == to_iso(when + timedelta(days=1))
    assert "open_pickup_proposal" not in doc
    assert _card(world, card["id"])["pickup"]["status"] == "accepted"
    assert res.json()["message"]["pickup"]["status"] == "accepted"
    # Nobody is paid or refunded by agreeing a pickup
    assert world.payments_to("owner") == []
    assert world.refunds_to("buyer") == []

    swap = world.call("GET", "/swaps/requests", "buyer").json()["as_requester"][0]
    assert swap["pickup_time"] == to_iso(when)
    assert swap["pickup_spot"] == "Library entrance"


def test_the_proposer_is_notified_when_accepted(setup):
    world, _, conversation_id = setup
    card = _suggest(world, conversation_id, _at(1)).json()
    _accept(world, conversation_id, card["id"])

    (sent,) = _notifications(world, "pickup_accepted")
    assert sent["user_id"] == "buyer"
    assert sent["metadata"]["conversation_id"] == conversation_id


def test_accepting_twice_is_refused(setup):
    world, _, conversation_id = setup
    card = _suggest(world, conversation_id, _at(1)).json()
    assert _accept(world, conversation_id, card["id"]).status_code == 200

    res = _accept(world, conversation_id, card["id"])

    assert res.status_code == 400
    assert res.json()["detail"] == "This suggestion was already accepted or replaced."
    assert len(_notifications(world, "pickup_accepted")) == 1


def test_an_accept_that_stopped_before_updating_the_card_is_finished(setup):
    world, request_id, conversation_id = setup
    card = _suggest(world, conversation_id, _at(1)).json()
    with patch(
        "services.conversation_service.update_message_where",
        side_effect=RuntimeError("db down"),
    ):
        with pytest.raises(RuntimeError):
            _accept(world, conversation_id, card["id"])
    assert world.swap_doc(request_id)["accepted_pickup_message_id"] == card["id"]
    assert _card(world, card["id"])["pickup"]["status"] == "suggested"

    res = _accept(world, conversation_id, card["id"])

    assert res.status_code == 200
    assert _card(world, card["id"])["pickup"]["status"] == "accepted"


def test_an_unknown_card_is_not_found(setup):
    world, _, conversation_id = setup
    assert _accept(world, conversation_id, "64b000000000000000000000").status_code == 404
    text = world.call(
        "POST", f"/conversations/{conversation_id}/messages", "buyer", json={"body": "hi"}
    ).json()
    assert _accept(world, conversation_id, text["id"]).status_code == 404


def test_a_suggestion_whose_time_has_passed_cannot_be_accepted(setup):
    world, _, conversation_id = setup
    card = _suggest(world, conversation_id, _at(1)).json()
    _card(world, card["id"])["pickup"]["time"] = to_iso(datetime.now() - timedelta(minutes=5))

    res = _accept(world, conversation_id, card["id"])

    assert res.status_code == 400
    assert res.json()["detail"] == "Pick a time in the future."


def test_no_accept_after_the_no_pickup_deadline_has_passed(setup):
    world, request_id, conversation_id = setup
    card = _suggest(world, conversation_id, _at(1)).json()
    world.swap_doc(request_id)["pickup_by"] = to_iso(datetime.now() - timedelta(minutes=1))

    res = _accept(world, conversation_id, card["id"])

    assert res.status_code == 400
    assert world.swap_doc(request_id)["status"] == "expired"
    assert "pickup_time" not in world.swap_doc(request_id)


# ---- replacing ---------------------------------------------------------------------------


def test_a_new_suggestion_replaces_the_open_one(setup):
    world, request_id, conversation_id = setup
    first = _suggest(world, conversation_id, _at(1), user="buyer").json()
    second = _suggest(world, conversation_id, _at(2), user="owner").json()

    assert _card(world, first["id"])["pickup"]["status"] == "replaced"
    assert world.swap_doc(request_id)["open_pickup_proposal"]["message_id"] == second["id"]
    assert _accept(world, conversation_id, first["id"], user="owner").status_code == 400
    assert _accept(world, conversation_id, second["id"], user="buyer").status_code == 200


def test_a_new_pickup_can_replace_the_agreed_one(setup):
    world, request_id, conversation_id = setup
    first = _suggest(world, conversation_id, _at(1)).json()
    _accept(world, conversation_id, first["id"])
    world.swap_doc(request_id)["overdue_notified_at"] = "2020-01-01T00:00:00.000000"

    later = _at(3, hour=10)
    second = _suggest(world, conversation_id, later, user="owner").json()
    # Until it's accepted, the agreed pickup stands
    assert world.swap_doc(request_id)["pickup_time"] == to_iso(_at(1))

    assert _accept(world, conversation_id, second["id"], user="buyer").status_code == 200
    doc = world.swap_doc(request_id)
    assert doc["pickup_time"] == to_iso(later)
    assert doc["pickup_by"] == to_iso(later + timedelta(days=1))
    assert "overdue_notified_at" not in doc
    assert _card(world, first["id"])["pickup"]["status"] == "replaced"
    assert _card(world, second["id"])["pickup"]["status"] == "accepted"


def test_a_suggestion_racing_another_still_replaces_the_one_before_it(setup):
    """Another suggestion lands between reading the swap and saving: the save
    must notice and replace that one, not the stale one it first read."""
    world, request_id, conversation_id = setup
    from services import swap_service

    first = _suggest(world, conversation_id, _at(1), user="buyer").json()
    stale = dict(world.swap_doc(request_id), id=request_id)
    stale.pop("open_pickup_proposal")  # as read before the first suggestion
    real_get = swap_service.get_swap_request
    reads = []

    async def stale_once(rid):
        reads.append(rid)
        return dict(stale) if len(reads) == 1 else await real_get(rid)

    with patch.object(swap_service, "get_swap_request", side_effect=stale_once):
        second = _suggest(world, conversation_id, _at(2), user="owner").json()

    assert _card(world, first["id"])["pickup"]["status"] == "replaced"
    assert world.swap_doc(request_id)["open_pickup_proposal"]["message_id"] == second["id"]


# ---- the deadline rule with an accepted pickup ----------------------------------------------


def test_an_accepted_pickup_does_not_expire_and_becomes_overdue_after_pickup_by(setup):
    world, request_id, conversation_id = setup
    when = _at(1)
    card = _suggest(world, conversation_id, when).json()
    _accept(world, conversation_id, card["id"])
    approved_at = _approved_at(world, request_id)

    # The 3-day no-pickup deadline has long passed: still never expires
    result = asyncio.run(run_pickup_deadlines(approved_at + timedelta(days=5)))

    assert result["expired"] == []
    assert result["overdue"] == [request_id]  # its pickup_by (pickup + 1 day) has passed
    doc = world.swap_doc(request_id)
    assert doc["status"] == "approved"
    assert world.refunds_to("buyer") == []
    assert world.payments_to("owner") == []


def test_an_accepted_pickup_is_not_overdue_before_its_pickup_by(setup):
    world, request_id, conversation_id = setup
    when = _at(1)
    card = _suggest(world, conversation_id, when).json()
    _accept(world, conversation_id, card["id"])

    result = asyncio.run(run_pickup_deadlines(when + timedelta(hours=23)))

    assert result == {"expired": [], "overdue": []}


# ---- pickup spots ----------------------------------------------------------------------------


def test_spots_default_list(world):
    res = world.call("GET", "/pickup-spots")
    assert res.status_code == 200
    assert res.json()["spots"] == [
        "Library entrance",
        "Main building lobby",
        "Student center",
        "Residence hall lobby",
    ]


def test_spots_for_a_university_with_its_own_list(world):
    with patch.dict(
        "config_defaults.pickup_spots.PICKUP_SPOTS_BY_UNIVERSITY",
        {"Campus U": ["North gate"]},
    ):
        assert world.call(
            "GET", "/pickup-spots", params={"university": "Campus U"}
        ).json()["spots"] == ["North gate"]
        assert world.call(
            "GET", "/pickup-spots", params={"university": "Elsewhere"}
        ).json()["spots"][0] == "Library entrance"


def test_suggestions_use_the_items_university_spots(setup):
    world, _, conversation_id = setup
    world.item_doc()["university"] = "Campus U"
    with patch.dict(
        "config_defaults.pickup_spots.PICKUP_SPOTS_BY_UNIVERSITY",
        {"Campus U": ["North gate"]},
    ):
        assert _suggest(world, conversation_id, _at(1), spot="North gate").status_code == 201
        assert _suggest(world, conversation_id, _at(1), spot="Library entrance").status_code == 400
