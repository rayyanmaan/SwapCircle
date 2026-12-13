"""Once-only credits: a refund tied to a reference is paid out at most once,
and a refund that failed part way is finished, not repeated or lost."""

import asyncio
from unittest.mock import patch

import pytest
from bson import ObjectId

from services import credit_service
from tests.fake_mongo import FakeDB

REF = "pickup_expired_refund:abc"


@pytest.fixture
def db():
    fake = FakeDB()
    with patch("services.credit_service.get_db", return_value=fake):
        yield fake


def _user(db, credits=7.0):
    oid = ObjectId()
    db["users"].docs.append({"_id": oid, "username": "buyer", "credits": credits})
    return str(oid)


def _balance(db, user_id):
    return next(u for u in db["users"].docs if str(u["_id"]) == user_id)["credits"]


def _ledger(db, ref=REF):
    return [t for t in db["transactions"].docs if t.get("reference_id") == ref]


def _refund(user_id, amount=3.0, ref=REF):
    return credit_service.refund_credits(user_id=user_id, amount=amount, reference_id=ref)


def test_a_referenced_refund_is_paid_once(db):
    user_id = _user(db)

    assert asyncio.run(_refund(user_id)) == 10.0
    assert asyncio.run(_refund(user_id)) == 10.0

    assert _balance(db, user_id) == 10.0
    assert len(_ledger(db)) == 1
    assert _ledger(db)[0]["amount"] == 3.0


def test_a_ledger_entry_alone_does_not_count_as_refunded(db):
    # The ledger entry was written but the balance update never happened.
    user_id = _user(db)
    db["transactions"].docs.append(
        {"_id": ObjectId(), "user_id": user_id, "amount": 3.0, "reference_id": REF}
    )

    asyncio.run(_refund(user_id))

    assert _balance(db, user_id) == 10.0
    assert len(_ledger(db)) == 1  # the existing entry, not a second one


def test_a_failed_ledger_write_is_finished_by_a_retry_without_paying_again(db):
    """The refund was made but its ledger entry couldn't be written: the call
    still succeeds (the entry stays pending on the user), and a retry writes
    the entry without paying again."""
    user_id = _user(db)
    real_insert = db["transactions"].insert_one

    async def down(*args, **kwargs):
        raise RuntimeError("ledger down")

    db["transactions"].insert_one = down
    assert asyncio.run(_refund(user_id)) == 10.0
    assert _balance(db, user_id) == 10.0
    assert _ledger(db) == []

    db["transactions"].insert_one = real_insert
    asyncio.run(_refund(user_id))

    assert _balance(db, user_id) == 10.0
    assert len(_ledger(db)) == 1


def test_two_refunds_at_once_pay_once(db):
    user_id = _user(db)

    async def both():
        await asyncio.gather(_refund(user_id), _refund(user_id))

    asyncio.run(both())
    assert _balance(db, user_id) == 10.0


def test_different_references_are_separate_refunds(db):
    user_id = _user(db)
    asyncio.run(_refund(user_id, ref="a"))
    asyncio.run(_refund(user_id, ref="b"))
    assert _balance(db, user_id) == 13.0


def test_unknown_user_is_an_error(db):
    with pytest.raises(ValueError):
        asyncio.run(_refund(str(ObjectId())))


def test_add_credits_with_a_reference_is_once_only_too(db):
    user_id = _user(db)
    for _ in range(2):
        asyncio.run(credit_service.add_credits(user_id=user_id, amount=2.0, reference_id="x"))
    assert _balance(db, user_id) == 9.0
