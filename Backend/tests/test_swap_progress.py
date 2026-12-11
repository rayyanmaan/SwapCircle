"""Swap progress tracker: who acts next on every swap the app returns."""

from datetime import datetime, timedelta

import pytest
from bson import ObjectId

from services import swap_progress
from services.swap_progress import next_step
from tests.swap_world import SwapWorld


@pytest.fixture
def world():
    with SwapWorld(item_credits=3.0) as w:
        yield w


def _at(days=1, hour=14):
    base = datetime.now() + timedelta(days=days)
    return base.replace(hour=hour, minute=0, second=0, microsecond=0)


def _conversation(world, user="buyer"):
    res = world.call("POST", "/conversations", user, json={"item_id": world.item_id})
    assert res.status_code == 200, res.text
    return res.json()["id"]


def _suggest(world, conversation_id, user="buyer", days=1):
    body = {"time": _at(days).strftime("%Y-%m-%dT%H:%M"), "spot": "Library entrance"}
    res = world.call("POST", f"/conversations/{conversation_id}/pickup", user, json=body)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _accept(world, conversation_id, message_id, user="owner"):
    res = world.call("POST", f"/conversations/{conversation_id}/pickup/{message_id}/accept", user)
    assert res.status_code == 200, res.text
    return res.json()


def _approved(world):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    return request_id


def _step(swap):
    return (swap["next_actor"], swap["next_action"])


def _as_owner(world, request_id):
    data = world.call("GET", "/swaps/requests", "owner").json()
    return next(s for s in data["as_owner"] if s["id"] == request_id)


def _as_buyer(world, request_id):
    data = world.call("GET", "/swaps/requests", "buyer").json()
    return next(s for s in data["as_requester"] if s["id"] == request_id)


def _both(world, request_id):
    """The same swap as the owner and the buyer each get it."""
    return _step(_as_owner(world, request_id)), _step(_as_buyer(world, request_id))


def _in_history(world, request_id, user):
    return next(s for s in world.call("GET", "/swaps/history", user).json() if s["id"] == request_id)


# ---- the rules, one row at a time ----------------------------------------------------------


SWAP = {"requester_id": "buyer", "owner_id": "owner"}


def test_pending_waits_on_the_owner():
    assert next_step({**SWAP, "status": "pending"}) == {
        "next_actor": "owner",
        "next_action": "approve_or_decline",
    }


def test_approved_with_no_pickup_is_for_either_to_suggest():
    assert next_step({**SWAP, "status": "approved"}) == {
        "next_actor": "either",
        "next_action": "suggest_pickup",
    }


def test_an_open_suggestion_from_the_buyer_waits_on_the_owner():
    swap = {**SWAP, "status": "approved", "open_pickup_proposal": {"message_id": "m1", "proposed_by": "buyer"}}
    assert next_step(swap) == {"next_actor": "owner", "next_action": "respond_to_pickup"}


def test_an_open_suggestion_from_the_owner_waits_on_the_buyer():
    swap = {**SWAP, "status": "approved", "open_pickup_proposal": {"message_id": "m1", "proposed_by": "owner"}}
    assert next_step(swap) == {"next_actor": "buyer", "next_action": "respond_to_pickup"}


def test_the_owner_can_come_from_the_item_when_the_swap_has_none():
    swap = {
        "requester_id": "buyer",
        "status": "approved",
        "open_pickup_proposal": {"message_id": "m1", "proposed_by": "owner"},
    }
    assert next_step(swap, owner_id="owner")["next_actor"] == "buyer"


def test_a_suggestion_from_someone_unknown_can_be_answered_by_either():
    swap = {**SWAP, "status": "approved", "open_pickup_proposal": {"message_id": "m1", "proposed_by": "ghost"}}
    assert next_step(swap) == {"next_actor": "either", "next_action": "respond_to_pickup"}


def test_an_accepted_pickup_waits_on_the_buyer():
    swap = {**SWAP, "status": "approved", "pickup_time": "2027-01-02T14:00:00"}
    assert next_step(swap) == {"next_actor": "buyer", "next_action": "confirm_or_decline_item"}


def test_an_open_suggestion_comes_before_an_agreed_pickup():
    swap = {
        **SWAP,
        "status": "approved",
        "pickup_time": "2027-01-02T14:00:00",
        "open_pickup_proposal": {"message_id": "m2", "proposed_by": "owner"},
    }
    assert next_step(swap) == {"next_actor": "buyer", "next_action": "respond_to_pickup"}


def test_an_empty_open_suggestion_doesnt_count():
    swap = {**SWAP, "status": "approved", "open_pickup_proposal": {}}
    assert next_step(swap)["next_action"] == "suggest_pickup"


@pytest.mark.parametrize(
    "status", ["completed", "rejected", "cancelled", "declined_at_pickup", "expired", "something_new", None]
)
def test_an_ended_or_unknown_swap_has_no_next_step(status):
    swap = {
        **SWAP,
        "status": status,
        "pickup_time": "2027-01-02T14:00:00",
        "open_pickup_proposal": {"message_id": "m1", "proposed_by": "buyer"},
    }
    assert next_step(swap) == {"next_actor": "none", "next_action": "none"}


def test_the_values_are_the_documented_ones():
    actions = {
        swap_progress.APPROVE_OR_DECLINE,
        swap_progress.SUGGEST_PICKUP,
        swap_progress.RESPOND_TO_PICKUP,
        swap_progress.CONFIRM_OR_DECLINE_ITEM,
        swap_progress.NO_ACTION,
    }
    assert actions == {
        "approve_or_decline",
        "suggest_pickup",
        "respond_to_pickup",
        "confirm_or_decline_item",
        "none",
    }


# ---- through the API, for both people -----------------------------------------------------


def test_a_pending_request_shows_the_owners_turn_to_both(world):
    request_id = world.request_swap()

    assert _both(world, request_id) == (("owner", "approve_or_decline"),) * 2


def test_an_approved_swap_asks_either_to_suggest_a_pickup(world):
    request_id = _approved(world)

    assert _both(world, request_id) == (("either", "suggest_pickup"),) * 2


def test_a_buyers_suggestion_is_the_owners_to_answer(world):
    request_id = _approved(world)
    _suggest(world, _conversation(world), user="buyer")

    assert _both(world, request_id) == (("owner", "respond_to_pickup"),) * 2


def test_an_owners_suggestion_is_the_buyers_to_answer(world):
    request_id = _approved(world)
    _suggest(world, _conversation(world), user="owner")

    assert _both(world, request_id) == (("buyer", "respond_to_pickup"),) * 2


def test_an_accepted_pickup_is_the_buyers_to_confirm(world):
    request_id = _approved(world)
    conversation_id = _conversation(world)
    _accept(world, conversation_id, _suggest(world, conversation_id, user="buyer"), user="owner")

    assert _both(world, request_id) == (("buyer", "confirm_or_decline_item"),) * 2


def test_a_new_suggestion_after_agreeing_is_answered_first(world):
    request_id = _approved(world)
    conversation_id = _conversation(world)
    _accept(world, conversation_id, _suggest(world, conversation_id, user="buyer"), user="owner")
    _suggest(world, conversation_id, user="buyer", days=2)

    assert _both(world, request_id) == (("owner", "respond_to_pickup"),) * 2


def test_a_completed_swap_has_no_next_step_in_history(world):
    request_id = _approved(world)
    world.confirm(request_id)

    for user in ("owner", "buyer"):
        assert _step(_in_history(world, request_id, user)) == ("none", "none")
    assert _step(_as_buyer(world, request_id)) == ("none", "none")


def test_a_rejected_swap_has_no_next_step(world):
    request_id = world.request_swap()
    res = world.call("POST", f"/swaps/items/{world.item_id}/requests/{request_id}/reject", "owner")
    assert res.status_code == 200, res.text

    # History lists completed, declined-at-pickup and expired swaps only.
    assert _step(_as_buyer(world, request_id)) == ("none", "none")


def test_a_cancelled_swap_has_no_next_step(world):
    request_id = world.request_swap()
    res = world.call("POST", f"/swaps/items/{world.item_id}/cancel", "buyer")
    assert res.status_code == 200, res.text

    assert _step(_as_buyer(world, request_id)) == ("none", "none")


def test_a_swap_declined_at_pickup_has_no_next_step(world):
    request_id = _approved(world)
    assert world.decline(request_id).status_code == 200

    for user in ("owner", "buyer"):
        assert _step(_in_history(world, request_id, user)) == ("none", "none")


def test_an_expired_swap_has_no_next_step(world):
    oid = ObjectId()
    world.db["swap_requests"].docs.append(
        {"_id": oid, "item_id": world.item_id, "requester_id": "buyer", "owner_id": "owner",
         "status": "expired", "credits_required": 3.0}
    )

    assert _step(_in_history(world, str(oid), "buyer")) == ("none", "none")


def test_an_old_request_without_an_owner_still_finds_who_answers(world):
    """The owner comes from the item when the request doesn't store it."""
    request_id = _approved(world)
    _suggest(world, _conversation(world), user="owner")
    world.swap_doc(request_id).pop("owner_id")

    assert _step(_as_buyer(world, request_id)) == ("buyer", "respond_to_pickup")


# ---- the conversation header --------------------------------------------------------------


def test_the_conversation_carries_the_next_step(world):
    _approved(world)
    conversation_id = _conversation(world)

    swap = world.call("GET", f"/conversations/{conversation_id}", "owner").json()["swap"]
    assert _step(swap) == ("either", "suggest_pickup")
    assert swap["overdue"] is False

    _suggest(world, conversation_id, user="owner")
    swap = world.call("GET", f"/conversations/{conversation_id}", "buyer").json()["swap"]
    assert _step(swap) == ("buyer", "respond_to_pickup")


def test_accepting_returns_the_new_next_step(world):
    _approved(world)
    conversation_id = _conversation(world)

    result = _accept(world, conversation_id, _suggest(world, conversation_id, user="owner"), user="buyer")

    assert _step(result["swap"]) == ("buyer", "confirm_or_decline_item")


def test_an_overdue_pickup_says_so_in_the_conversation(world):
    request_id = _approved(world)
    conversation_id = _conversation(world)
    _accept(world, conversation_id, _suggest(world, conversation_id), user="owner")
    world.swap_doc(request_id)["pickup_by"] = (datetime.now() - timedelta(hours=1)).isoformat()

    swap = world.call("GET", f"/conversations/{conversation_id}", "buyer").json()["swap"]

    assert swap["overdue"] is True
    assert _step(swap) == ("buyer", "confirm_or_decline_item")


# ---- opening the conversation from a swap -------------------------------------------------


def test_either_person_opens_the_same_conversation(world):
    request_id = _approved(world)

    by_owner = world.call("POST", f"/swaps/requests/{request_id}/conversation", "owner")
    by_buyer = world.call("POST", f"/swaps/requests/{request_id}/conversation", "buyer")

    assert by_owner.status_code == by_buyer.status_code == 200
    assert by_owner.json()["id"] == by_buyer.json()["id"]
    assert len(world.db["conversations"].docs) == 1


def test_it_reuses_the_conversation_the_buyer_already_started(world):
    request_id = _approved(world)
    existing = _conversation(world)

    res = world.call("POST", f"/swaps/requests/{request_id}/conversation", "owner")

    assert res.json()["id"] == existing


def test_someone_outside_the_swap_cant_open_it(world):
    request_id = _approved(world)

    res = world.call("POST", f"/swaps/requests/{request_id}/conversation", "third")

    assert res.status_code == 403
    assert world.db["conversations"].docs == []


def test_opening_needs_a_login(world):
    request_id = _approved(world)

    assert world.call("POST", f"/swaps/requests/{request_id}/conversation").status_code == 401


def test_an_unknown_swap_is_404(world):
    res = world.call("POST", f"/swaps/requests/{ObjectId()}/conversation", "buyer")

    assert res.status_code == 404


def test_a_swap_whose_item_is_gone_has_no_conversation_to_open(world):
    request_id = _approved(world)
    world.db["items"].docs.clear()

    res = world.call("POST", f"/swaps/requests/{request_id}/conversation", "buyer")

    assert res.status_code == 400
    assert world.db["conversations"].docs == []


def test_opening_changes_nothing_about_the_swap(world):
    request_id = _approved(world)
    before = dict(world.swap_doc(request_id))
    balances = dict(world.balances)

    world.call("POST", f"/swaps/requests/{request_id}/conversation", "owner")

    assert world.swap_doc(request_id) == before
    assert world.balances == balances
