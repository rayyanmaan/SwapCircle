"""Item chat and inbox: conversations between a buyer and an item's owner."""

import asyncio

import pytest

from tests.swap_world import SwapWorld


@pytest.fixture
def world():
    with SwapWorld(item_credits=3.0) as w:
        yield w


def _open(world, user="buyer", item_id=None):
    return world.call(
        "POST", "/conversations", user, json={"item_id": item_id or world.item_id}
    )


def _conversation(world, user="buyer"):
    res = _open(world, user)
    assert res.status_code == 200, res.text
    return res.json()["id"]


def _send(world, conversation_id, body, user="buyer"):
    return world.call(
        "POST", f"/conversations/{conversation_id}/messages", user, json={"body": body}
    )


def _unread(world, user):
    res = world.call("GET", "/conversations/unread-count", user)
    assert res.status_code == 200, res.text
    return res.json()["count"]


def _add_item(world, title, owner="owner"):
    from bson import ObjectId

    oid = ObjectId()
    world.db["items"].docs.append(
        {"_id": oid, "title": title, "owner_id": owner, "status": "available", "images": []}
    )
    return str(oid)


# ---- starting a conversation ----------------------------------------------------


def test_buyer_opens_a_conversation_with_the_owner(world):
    res = _open(world)

    assert res.status_code == 200, res.text
    data = res.json()
    assert data["role"] == "buyer"
    assert data["owner_id"] == "owner"
    assert data["buyer_id"] == "buyer"
    assert data["other_user"]["username"] == "owner"
    assert data["item"]["title"] == "Olive jacket"
    assert data["unread_count"] == 0


def test_messaging_again_opens_the_same_conversation(world):
    first = _open(world).json()["id"]
    second = _open(world).json()["id"]

    assert first == second
    assert len(world.db["conversations"].docs) == 1


def test_each_buyer_gets_their_own_conversation(world):
    assert _open(world, "buyer").json()["id"] != _open(world, "third").json()["id"]


def test_owner_cannot_start_a_conversation_on_their_own_item(world):
    res = _open(world, "owner")
    assert res.status_code == 403
    assert world.db["conversations"].docs == []


def test_opening_a_conversation_on_a_missing_item_is_404(world):
    assert _open(world, item_id="6b1a95f1c2686ccec3d92999").status_code == 404


def test_opening_a_conversation_needs_a_signed_in_user(world):
    res = world.call("POST", "/conversations", json={"item_id": world.item_id})
    assert res.status_code == 401


# ---- who can read and write -------------------------------------------------------


def test_owner_can_read_and_reply(world):
    conversation_id = _conversation(world)
    assert _send(world, conversation_id, "Is it still available?").status_code == 201

    view = world.call("GET", f"/conversations/{conversation_id}", "owner")
    assert view.status_code == 200
    assert view.json()["role"] == "owner"
    assert view.json()["other_user"]["username"] == "buyer"
    assert _send(world, conversation_id, "Yes it is", user="owner").status_code == 201

    messages = world.call("GET", f"/conversations/{conversation_id}/messages", "buyer").json()
    assert [(m["sender_id"], m["body"]) for m in messages] == [
        ("buyer", "Is it still available?"),
        ("owner", "Yes it is"),
    ]


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("GET", "/conversations/{id}", None),
        ("GET", "/conversations/{id}/messages", None),
        ("POST", "/conversations/{id}/messages", {"body": "hi"}),
        ("POST", "/conversations/{id}/read", None),
    ],
)
def test_a_third_user_gets_404_everywhere(world, method, path, body):
    conversation_id = _conversation(world)
    _send(world, conversation_id, "Hello")

    res = world.call(method, path.format(id=conversation_id), "third", json=body)

    assert res.status_code == 404
    assert len(world.db["messages"].docs) == 1


def test_a_third_user_does_not_see_it_in_their_inbox(world):
    _send(world, _conversation(world), "Hello")
    assert world.call("GET", "/conversations", "third").json() == []
    assert _unread(world, "third") == 0


def test_unknown_and_malformed_ids_are_404(world):
    for conversation_id in ("6b1a95f1c2686ccec3d92999", "not-an-id"):
        res = world.call("GET", f"/conversations/{conversation_id}", "buyer")
        assert res.status_code == 404


def test_reading_conversations_needs_a_signed_in_user(world):
    conversation_id = _conversation(world)
    assert world.call("GET", "/conversations").status_code == 401
    assert world.call("GET", f"/conversations/{conversation_id}/messages").status_code == 401
    assert world.call("GET", "/conversations/unread-count").status_code == 401


# ---- sending, previews and unread -------------------------------------------------


def test_sending_updates_preview_time_and_the_other_persons_unread(world):
    conversation_id = _conversation(world)

    res = _send(world, conversation_id, "Is it still available?")

    assert res.status_code == 201
    message = res.json()
    assert message["type"] == "text"
    assert message["sender_id"] == "buyer"
    doc = world.db["conversations"].docs[0]
    assert doc["last_message_preview"] == "Is it still available?"
    assert doc["last_message_at"] == message["created_at"]
    assert _unread(world, "owner") == 1
    assert _unread(world, "buyer") == 0


def test_unread_counts_conversations_not_messages(world):
    conversation_id = _conversation(world)
    _send(world, conversation_id, "One")
    _send(world, conversation_id, "Two")

    assert _unread(world, "owner") == 1
    view = world.call("GET", f"/conversations/{conversation_id}", "owner").json()
    assert view["unread_count"] == 2


def _read(world, conversation_id, user, up_to=None):
    body = {"up_to": up_to} if up_to else None
    return world.call("POST", f"/conversations/{conversation_id}/read", user, json=body)


def test_reading_clears_only_your_own_unread(world):
    conversation_id = _conversation(world)
    _send(world, conversation_id, "Hello")
    reply = _send(world, conversation_id, "Hi back", user="owner").json()
    assert _unread(world, "buyer") == 1

    res = _read(world, conversation_id, "buyer", up_to=reply["created_at"])

    assert res.status_code == 200
    assert res.json()["unread_count"] == 0
    assert _unread(world, "buyer") == 0
    assert _unread(world, "owner") == 1  # the owner hasn't read "Hello" yet


def test_replying_does_not_mark_unseen_messages_read(world):
    conversation_id = _conversation(world)
    _send(world, conversation_id, "Are you there?")
    # The owner replies without having loaded the buyer's message
    _send(world, conversation_id, "Hello!", user="owner")
    assert _unread(world, "owner") == 1


def test_read_only_clears_up_to_the_last_message_the_reader_saw(world):
    conversation_id = _conversation(world)
    seen = _send(world, conversation_id, "First").json()
    _send(world, conversation_id, "Second, not loaded yet")

    res = _read(world, conversation_id, "owner", up_to=seen["created_at"])

    assert res.json()["unread_count"] == 1
    assert _unread(world, "owner") == 1
    view = world.call("GET", f"/conversations/{conversation_id}", "owner").json()
    assert view["unread_count"] == 1


def test_an_older_read_never_unreads_anything(world):
    conversation_id = _conversation(world)
    first = _send(world, conversation_id, "First").json()
    second = _send(world, conversation_id, "Second").json()
    _read(world, conversation_id, "owner", up_to=second["created_at"])

    _read(world, conversation_id, "owner", up_to=first["created_at"])

    assert _unread(world, "owner") == 0


def test_read_without_a_time_marks_everything_read(world):
    conversation_id = _conversation(world)
    _send(world, conversation_id, "One")
    _send(world, conversation_id, "Two")
    assert _read(world, conversation_id, "owner").json()["unread_count"] == 0
    assert _unread(world, "owner") == 0


def test_read_with_a_bad_time_is_422(world):
    conversation_id = _conversation(world)
    assert _read(world, conversation_id, "owner", up_to="zzz").status_code == 422


# ---- a send that fails part way ------------------------------------------------


def _send_with_id(world, conversation_id, body, client_message_id, user="buyer"):
    return world.call(
        "POST",
        f"/conversations/{conversation_id}/messages",
        user,
        json={"body": body, "client_message_id": client_message_id},
    )


def test_a_failed_inbox_update_is_finished_by_retrying_without_a_duplicate(world):
    from unittest.mock import AsyncMock, patch

    from services import conversation_service

    conversation_id = _conversation(world)
    with patch.object(
        conversation_service,
        "sync_conversation",
        AsyncMock(side_effect=RuntimeError("write failed")),
    ):
        failed = _send_with_id(world, conversation_id, "First message", "c-1")

    assert failed.status_code == 500
    assert world.call("GET", "/conversations", "owner").json() == []  # not shown yet

    retry = _send_with_id(world, conversation_id, "First message", "c-1")

    assert retry.status_code == 201
    assert len(world.db["messages"].docs) == 1
    inbox = world.call("GET", "/conversations", "owner").json()
    assert [c["last_message_preview"] for c in inbox] == ["First message"]
    assert _unread(world, "owner") == 1


def test_the_next_fetch_fixes_an_unfinished_inbox_update(world):
    from unittest.mock import AsyncMock, patch

    from services import conversation_service

    conversation_id = _conversation(world)
    with patch.object(
        conversation_service,
        "sync_conversation",
        AsyncMock(side_effect=RuntimeError("write failed")),
    ):
        _send_with_id(world, conversation_id, "First message", "c-1")

    # The sender's page checks for messages and the inbox catches up
    world.call("GET", f"/conversations/{conversation_id}/messages", "buyer")

    assert world.call("GET", "/conversations", "owner").json()[0]["last_message_preview"] == (
        "First message"
    )
    assert _unread(world, "owner") == 1


def test_the_same_client_message_id_is_stored_once(world):
    conversation_id = _conversation(world)
    first = _send_with_id(world, conversation_id, "Hello", "c-1").json()
    again = _send_with_id(world, conversation_id, "Hello", "c-1").json()

    assert first["id"] == again["id"]
    assert len(world.db["messages"].docs) == 1
    assert _unread(world, "owner") == 1
    assert world.call("GET", f"/conversations/{conversation_id}", "owner").json()[
        "unread_count"
    ] == 1


def test_client_message_ids_are_per_conversation(world):
    other_item = _add_item(world, "Denim skirt")
    a = _conversation(world)
    b = _open(world, item_id=other_item).json()["id"]
    _send_with_id(world, a, "Hello", "c-1")
    _send_with_id(world, b, "Hello", "c-1")
    assert len(world.db["messages"].docs) == 2


def test_preview_is_the_first_80_characters(world):
    conversation_id = _conversation(world)
    _send(world, conversation_id, "x" * 200)
    assert world.db["conversations"].docs[0]["last_message_preview"] == "x" * 80


def test_messages_are_trimmed(world):
    conversation_id = _conversation(world)
    assert _send(world, conversation_id, "  hello  ").json()["body"] == "hello"


@pytest.mark.parametrize("body", ["", "   ", "x" * 1001])
def test_empty_and_too_long_messages_are_rejected(world, body):
    conversation_id = _conversation(world)
    assert _send(world, conversation_id, body).status_code == 422
    assert world.db["messages"].docs == []
    assert world.db["conversations"].docs[0]["last_message_at"] is None


def test_a_message_of_exactly_1000_characters_is_accepted(world):
    conversation_id = _conversation(world)
    assert _send(world, conversation_id, "x" * 1000).status_code == 201


def test_missing_body_is_rejected(world):
    conversation_id = _conversation(world)
    res = world.call("POST", f"/conversations/{conversation_id}/messages", "buyer", json={})
    assert res.status_code == 422


def test_html_is_stored_as_plain_text(world):
    conversation_id = _conversation(world)
    body = '<img src=x onerror="alert(1)">'
    _send(world, conversation_id, body)
    messages = world.call("GET", f"/conversations/{conversation_id}/messages", "owner").json()
    assert messages[0]["body"] == body


def test_new_messages_do_not_create_notifications(world):
    conversation_id = _conversation(world)
    _send(world, conversation_id, "Hello")
    _send(world, conversation_id, "Hi", user="owner")
    world.notify_mock.assert_not_awaited()


# ---- reading messages ----------------------------------------------------------


def test_opening_a_long_conversation_returns_the_newest_500_oldest_first(world):
    conversation_id = _conversation(world)
    world.db["messages"].docs.extend(
        {
            "conversation_id": conversation_id,
            "sender_id": "buyer",
            "type": "text",
            "body": f"m{i}",
            "created_at": f"2026-12-12T10:{i // 60:02d}:{i % 60:02d}.000000",
        }
        for i in range(505)
    )

    messages = world.call("GET", f"/conversations/{conversation_id}/messages", "owner").json()

    assert len(messages) == 500
    assert messages[0]["body"] == "m5"
    assert messages[-1]["body"] == "m504"


def test_messages_after_a_time_returns_only_newer_ones(world):
    conversation_id = _conversation(world)
    first = _send(world, conversation_id, "First").json()
    _send(world, conversation_id, "Second", user="owner")

    res = world.call(
        "GET",
        f"/conversations/{conversation_id}/messages",
        "buyer",
        params={"after": first["created_at"]},
    )

    assert [m["body"] for m in res.json()] == ["Second"]


# ---- the inbox -----------------------------------------------------------------


def test_inbox_lists_newest_first(world):
    other_item = _add_item(world, "Denim skirt")
    jacket = _conversation(world)
    skirt = _open(world, item_id=other_item).json()["id"]
    _send(world, jacket, "About the jacket")
    _send(world, skirt, "About the skirt")

    inbox = world.call("GET", "/conversations", "owner").json()
    assert [c["id"] for c in inbox] == [skirt, jacket]
    assert inbox[0]["last_message_preview"] == "About the skirt"
    assert inbox[0]["item"]["title"] == "Denim skirt"
    assert inbox[0]["other_user"]["username"] == "buyer"

    _send(world, jacket, "Newer", user="owner")
    inbox = world.call("GET", "/conversations", "owner").json()
    assert [c["id"] for c in inbox] == [jacket, skirt]


def test_owner_only_sees_a_conversation_once_it_has_a_message(world):
    conversation_id = _conversation(world)
    assert [c["id"] for c in world.call("GET", "/conversations", "buyer").json()] == [
        conversation_id
    ]
    assert world.call("GET", "/conversations", "owner").json() == []

    _send(world, conversation_id, "Hello")
    assert len(world.call("GET", "/conversations", "owner").json()) == 1


def test_a_deleted_item_keeps_the_conversation_readable(world):
    conversation_id = _conversation(world)
    _send(world, conversation_id, "Is it still available?")
    world.db["items"].docs.clear()

    view = world.call("GET", f"/conversations/{conversation_id}", "owner")
    assert view.status_code == 200
    assert view.json()["item"] is None
    messages = world.call("GET", f"/conversations/{conversation_id}/messages", "buyer")
    assert [m["body"] for m in messages.json()] == ["Is it still available?"]
    assert _send(world, conversation_id, "Oh, it's gone").status_code == 201
    assert world.call("GET", "/conversations", "buyer").json()[0]["item"] is None


# ---- storage --------------------------------------------------------------------


def test_indexes_include_one_conversation_per_item_and_buyer(world):
    from services import conversation_service

    asyncio.run(conversation_service.ensure_conversation_indexes())

    conversation_indexes = world.db["conversations"].indexes
    assert ([("item_id", 1), ("buyer_id", 1)], {"unique": True}) in conversation_indexes
    assert ([("conversation_id", 1), ("created_at", 1)], {}) in world.db["messages"].indexes
    assert (
        [("conversation_id", 1), ("client_message_id", 1)],
        {"unique": True, "partialFilterExpression": {"client_message_id": {"$exists": True}}},
    ) in world.db["messages"].indexes
