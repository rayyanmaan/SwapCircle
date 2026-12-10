"""Credit changes run in one MongoDB transaction where the server supports
it. Only a server without transactions (standalone, local development) falls
back to separate writes, and no other failure ever repeats the change. Either
way the balance only changes with one atomic write, and every change ends up
in the ledger exactly once."""

import asyncio
from unittest.mock import patch

import pytest
from bson import ObjectId
from pymongo.errors import DuplicateKeyError, OperationFailure

from services import credit_service
from tests.fake_mongo import FakeDB

STANDALONE = OperationFailure(
    "Transaction numbers are only allowed on a replica set member or mongos", code=20
)


class FakeSession:
    def __init__(self, behaviour):
        self.behaviour = behaviour  # None: commit, or an exception to raise
        self.runs = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def with_transaction(self, work):
        self.runs += 1
        if self.behaviour is not None:
            raise self.behaviour
        return await work(self)


class FakeClient:
    def __init__(self, behaviour=None):
        self.session = FakeSession(behaviour)
        self.sessions_started = 0

    async def start_session(self):  # a coroutine, like Motor's
        self.sessions_started += 1
        return self.session


# ---- the helper ---------------------------------------------------------------


def _run_helper(client):
    calls = {"work": [], "fallback": 0}

    async def work(session):
        calls["work"].append(session)
        return "done in transaction"

    async def fallback():
        calls["fallback"] += 1
        return "done without transaction"

    result = asyncio.run(credit_service._with_transaction(client, work, fallback))
    return result, calls


def test_the_session_is_awaited_and_the_work_runs_in_a_transaction():
    client = FakeClient()
    result, calls = _run_helper(client)
    assert result == "done in transaction"
    assert client.sessions_started == 1
    assert calls["work"] == [client.session]
    assert calls["fallback"] == 0


def test_a_standalone_server_falls_back_once():
    client = FakeClient(STANDALONE)
    result, calls = _run_helper(client)
    assert result == "done without transaction"
    assert calls["fallback"] == 1


@pytest.mark.parametrize(
    "error",
    [
        OperationFailure("WriteConflict", code=112),
        OperationFailure("unknown commit result", code=50),
        OperationFailure("some other illegal operation", code=20),
        RuntimeError("network blip"),
    ],
)
def test_any_other_failure_is_raised_and_never_repeated_without_a_transaction(error):
    client = FakeClient(error)
    with pytest.raises(type(error)):
        _run_helper(client)
    # No second, non-transactional attempt: a commit that may have gone
    # through is never written again.
    assert client.session.runs == 1


# ---- add_credits and deduct_credits ----------------------------------------------

USER_ID = str(ObjectId())


def _world(behaviour=None, credits=10.0):
    db = FakeDB()
    db.client = FakeClient(behaviour)
    db["users"].docs.append({"_id": ObjectId(USER_ID), "credits": credits})
    return db


def _run(db, coro_fn):
    async def go():
        with patch.object(credit_service, "_get_db_optional", return_value=db):
            return await coro_fn()

    return asyncio.run(go())


def _user(db):
    return db["users"].docs[0]


def _ledger(db):
    return db["transactions"].docs


def _ledger_total(db):
    sign = {"swap_credit": 1, "credit_add": 1, "swap_debit": -1, "credit_deduct": -1}
    return sum(sign[e["type"]] * e["amount"] for e in _ledger(db))


@pytest.mark.parametrize("behaviour", [None, STANDALONE])
def test_add_credits_changes_the_balance_and_ledger_once(behaviour):
    db = _world(behaviour)
    new_balance = _run(db, lambda: credit_service.add_credits(USER_ID, 3.0, "swap_credit"))

    assert new_balance == 13.0
    assert _user(db)["credits"] == 13.0
    assert len(_ledger(db)) == 1 and _ledger(db)[0]["operation_id"]
    assert not _user(db).get("pending_ledger")


@pytest.mark.parametrize("behaviour", [None, STANDALONE])
def test_deduct_credits_changes_the_balance_and_ledger_once(behaviour):
    db = _world(behaviour)
    new_balance = _run(db, lambda: credit_service.deduct_credits(USER_ID, 4.0, "swap_debit"))

    assert new_balance == 6.0
    assert _user(db)["credits"] == 6.0
    assert len(_ledger(db)) == 1
    assert not _user(db).get("pending_ledger")


@pytest.mark.parametrize("behaviour", [None, STANDALONE])
def test_not_enough_credits_is_refused_and_nothing_changes(behaviour):
    db = _world(behaviour)
    with pytest.raises(ValueError, match="Insufficient credits"):
        _run(db, lambda: credit_service.deduct_credits(USER_ID, 50.0, "swap_debit"))

    assert _user(db)["credits"] == 10.0
    assert _ledger(db) == [] and not _user(db).get("pending_ledger")


@pytest.mark.parametrize("behaviour", [None, STANDALONE])
def test_an_unknown_user_is_refused(behaviour):
    db = _world(behaviour)
    with pytest.raises(ValueError, match="not found"):
        _run(db, lambda: credit_service.add_credits(str(ObjectId()), 3.0, "swap_credit"))
    assert _ledger(db) == []


def test_a_failed_transaction_is_not_retried_as_separate_writes():
    db = _world(OperationFailure("WriteConflict", code=112))
    with pytest.raises(OperationFailure):
        _run(db, lambda: credit_service.add_credits(USER_ID, 3.0, "swap_credit"))

    assert _user(db)["credits"] == 10.0
    assert _ledger(db) == []


def test_standalone_ledger_failure_keeps_the_change_and_the_next_call_writes_it():
    """The balance write went through, so the call succeeds (nothing retries
    it into a second change) and the entry is written later, once."""
    db = _world(STANDALONE)
    real_insert = db["transactions"].insert_one
    failures = {"left": 1}

    async def flaky_insert(doc, *args, **kwargs):
        if failures["left"]:
            failures["left"] -= 1
            raise RuntimeError("ledger write failed")
        return await real_insert(doc, *args, **kwargs)

    db["transactions"].insert_one = flaky_insert

    assert _run(db, lambda: credit_service.add_credits(USER_ID, 3.0, "swap_credit")) == 13.0
    assert _ledger(db) == []
    assert len(_user(db)["pending_ledger"]) == 1
    # Balance = opening + ledger + pending.
    assert _user(db)["credits"] == 10.0 + 3.0

    assert _run(db, lambda: credit_service.add_credits(USER_ID, 2.0, "swap_credit")) == 15.0
    assert len(_ledger(db)) == 2
    assert _user(db)["credits"] == 10.0 + _ledger_total(db)
    assert not _user(db)["pending_ledger"]


def test_a_pending_entry_already_in_the_ledger_is_not_written_twice():
    """The ledger write succeeded but removing it from pending did not: the
    next flush finds it in the ledger and only clears pending."""
    db = _world(STANDALONE)
    real_update = db["users"].update_one
    failures = {"left": 1}

    async def flaky_update(query, update, *args, **kwargs):
        if "$pull" in update and failures["left"]:
            failures["left"] -= 1
            raise RuntimeError("pull failed")
        return await real_update(query, update, *args, **kwargs)

    db["users"].update_one = flaky_update

    _run(db, lambda: credit_service.add_credits(USER_ID, 3.0, "swap_credit"))
    assert len(_ledger(db)) == 1 and len(_user(db)["pending_ledger"]) == 1

    assert _run(db, lambda: credit_service.flush_pending_ledger(db, USER_ID)) == 1
    assert _run(db, lambda: credit_service.flush_pending_ledger(db, USER_ID)) == 0
    assert len(_ledger(db)) == 1
    assert _user(db)["credits"] == 10.0 + _ledger_total(db)


def _interleave(db):
    """Yield to other tasks before every database call, so concurrent credit
    changes overlap the way they can against a real server."""
    for name in ("users", "transactions"):
        col = db[name]
        for method in ("find_one", "find_one_and_update", "update_one", "insert_one"):
            real = getattr(col, method)

            async def wrapped(*args, _real=real, **kwargs):
                await asyncio.sleep(0)
                return await _real(*args, **kwargs)

            setattr(col, method, wrapped)


@pytest.mark.parametrize("behaviour", [None, STANDALONE])
def test_concurrent_adds_lose_no_balance_update(behaviour):
    db = _world(behaviour)
    _interleave(db)

    async def many():
        return await asyncio.gather(
            *[credit_service.add_credits(USER_ID, 1.0, "swap_credit") for _ in range(20)]
        )

    _run(db, many)
    assert _user(db)["credits"] == 30.0
    assert len(_ledger(db)) == 20
    assert _user(db)["credits"] == 10.0 + _ledger_total(db)


@pytest.mark.parametrize("behaviour", [None, STANDALONE])
def test_concurrent_deducts_never_overdraw(behaviour):
    db = _world(behaviour)
    _interleave(db)

    async def many():
        return await asyncio.gather(
            *[credit_service.deduct_credits(USER_ID, 3.0, "swap_debit") for _ in range(5)],
            return_exceptions=True,
        )

    results = _run(db, many)
    refused = [r for r in results if isinstance(r, ValueError)]
    assert len(refused) == 2
    assert _user(db)["credits"] == 1.0
    assert len(_ledger(db)) == 3
    assert _user(db)["credits"] == 10.0 + _ledger_total(db)


def test_an_entry_written_at_the_same_moment_by_another_call_is_not_an_error():
    """Two calls can settle the same pending entry at once; the unique index
    turns the second insert away and that counts as already written."""
    db = _world(STANDALONE)
    real_insert = db["transactions"].insert_one

    async def racing_insert(doc, *args, **kwargs):
        await real_insert(dict(doc))  # the other call got there first
        raise DuplicateKeyError("E11000 duplicate key error")

    db["transactions"].insert_one = racing_insert

    assert _run(db, lambda: credit_service.add_credits(USER_ID, 3.0, "swap_credit")) == 13.0
    assert len(_ledger(db)) == 1
    assert not _user(db)["pending_ledger"]


# ---- credits tied to a reference, and history --------------------------------


def _run_on(db, coro_fn):
    async def go():
        with patch.object(credit_service, "_get_db_optional", return_value=db), patch.object(
            credit_service, "get_db", return_value=db
        ), patch("services.credit_service.get_db", return_value=db):
            return await coro_fn()

    return asyncio.run(go())


def test_a_referenced_payout_whose_reply_was_lost_is_not_repeated_on_retry():
    db = _world(STANDALONE)
    real_write = db["users"].find_one_and_update
    lost = {"left": 1}

    async def write_then_lose_reply(*args, **kwargs):
        result = await real_write(*args, **kwargs)
        if lost["left"]:
            lost["left"] -= 1
            raise RuntimeError("write result lost")
        return result

    db["users"].find_one_and_update = write_then_lose_reply
    payout = lambda: credit_service.add_credits(
        USER_ID, 3.0, "swap_credit", reference_id="swap_payout:r1"
    )

    with pytest.raises(RuntimeError, match="write result lost"):
        _run_on(db, payout)
    assert _run_on(db, lambda: credit_service.credit_reference_applied(USER_ID, "swap_payout:r1"))

    assert _run_on(db, payout) == 13.0
    assert _user(db)["credits"] == 13.0
    assert len(_ledger(db)) == 1


def test_an_unapplied_reference_is_reported_as_not_applied():
    db = _world(STANDALONE)
    assert not _run_on(db, lambda: credit_service.credit_reference_applied(USER_ID, "swap_payout:r1"))


def test_history_lists_a_change_whose_ledger_entry_is_still_pending():
    db = _world(STANDALONE)

    async def down(*args, **kwargs):
        raise RuntimeError("ledger temporarily down")

    real_insert = db["transactions"].insert_one
    db["transactions"].insert_one = down
    _run_on(db, lambda: credit_service.add_credits(USER_ID, 3.0, "swap_credit"))

    history = _run_on(db, lambda: credit_service.get_user_transactions(USER_ID))
    assert [e["amount"] for e in history] == [3.0]

    # Once the ledger is back, opening history writes the entry, still listed once.
    db["transactions"].insert_one = real_insert
    history = _run_on(db, lambda: credit_service.get_user_transactions(USER_ID))
    assert [e["amount"] for e in history] == [3.0]
    assert len(_ledger(db)) == 1 and not _user(db)["pending_ledger"]
