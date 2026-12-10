"""Credit changes run in one MongoDB transaction where the server supports
it. Only a server without transactions (standalone, local development) falls
back to separate writes, and no other failure ever repeats the change."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pymongo.errors import OperationFailure

from services import credit_service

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


@pytest.fixture
def ledger():
    """A user with 10 credits; records each ledger write and balance write."""
    state = {"credits": 10.0, "ledger": [], "balances": [], "sessions": []}

    async def get_user(user_id, session=None):
        state["sessions"].append(session)
        return {"id": user_id, "credits": state["credits"]}

    async def record(**kwargs):
        state["ledger"].append((kwargs["amount"], kwargs["transaction_type"], kwargs["session"]))

    async def update(user_id, updates, session=None):
        state["credits"] = updates["credits"]
        state["balances"].append((updates["credits"], session))
        return {"id": user_id, **updates}

    with patch("services.user_service.get_user_by_id", side_effect=get_user), patch(
        "services.user_service.update_user", side_effect=update
    ), patch.object(credit_service, "_record_transaction", side_effect=record):
        yield state


def _db_with(client):
    db = MagicMock()
    db.client = client
    return db


@pytest.mark.parametrize("behaviour", [None, STANDALONE])
def test_add_credits_writes_the_ledger_and_balance_once(ledger, behaviour):
    client = FakeClient(behaviour)
    with patch.object(credit_service, "_get_db_optional", return_value=_db_with(client)):
        new_balance = asyncio.run(credit_service.add_credits("u1", 3.0, "swap_credit"))

    assert new_balance == 13.0
    assert len(ledger["ledger"]) == 1 and len(ledger["balances"]) == 1
    expected_session = client.session if behaviour is None else None
    assert ledger["ledger"][0][2] is expected_session
    assert ledger["balances"][0][1] is expected_session


@pytest.mark.parametrize("behaviour", [None, STANDALONE])
def test_deduct_credits_writes_the_ledger_and_balance_once(ledger, behaviour):
    client = FakeClient(behaviour)
    with patch.object(credit_service, "_get_db_optional", return_value=_db_with(client)):
        new_balance = asyncio.run(credit_service.deduct_credits("u1", 4.0, "swap_debit"))

    assert new_balance == 6.0
    assert len(ledger["ledger"]) == 1 and len(ledger["balances"]) == 1


def test_not_enough_credits_is_refused_without_a_second_attempt(ledger):
    client = FakeClient()
    with patch.object(credit_service, "_get_db_optional", return_value=_db_with(client)):
        with pytest.raises(ValueError, match="Insufficient credits"):
            asyncio.run(credit_service.deduct_credits("u1", 50.0, "swap_debit"))

    assert ledger["ledger"] == [] and ledger["balances"] == []
    assert ledger["sessions"] == [client.session]  # read once, inside the transaction


def test_a_failed_transaction_is_not_retried_as_separate_writes(ledger):
    client = FakeClient(OperationFailure("WriteConflict", code=112))
    with patch.object(credit_service, "_get_db_optional", return_value=_db_with(client)):
        with pytest.raises(OperationFailure):
            asyncio.run(credit_service.add_credits("u1", 3.0, "swap_credit"))

    assert ledger["ledger"] == [] and ledger["balances"] == []
    assert ledger["credits"] == 10.0
