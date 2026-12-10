"""Credit service implementation for managing user credits and transactions using MongoDB.

This module handles all credit-related operations including:
- Adding credits to user accounts
- Deducting credits from user accounts
- Recording transactions for audit trail
- Maintaining data integrity through MongoDB transactions

Key features:
- Transactional operations: Ensures both user credits and transaction records
  are updated atomically using MongoDB transactions (see _with_transaction).
  A standalone server, which has no transactions, falls back to separate
  writes; no other failure ever does.
- Transaction history: Maintains a complete audit trail of all credit changes

This implementation follows #cs110-CodeReadability by using clear function names,
meaningful comments, and consistent error messages.
"""

from typing import List, Dict, Any, Optional
from bson import ObjectId
from pymongo.errors import DuplicateKeyError, OperationFailure
from datetime import datetime
from uuid import uuid4

from motor.motor_asyncio import AsyncIOMotorClientSession
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

# Import transaction type constants to avoid typos and ensure consistency
from utils.constants import (
    TRANSACTION_TYPE_CREDIT_ADD,
    TRANSACTION_TYPE_CREDIT_DEDUCT,
    TRANSACTION_TYPE_ITEM_UPLOAD,
    TRANSACTION_TYPE_SWAP_CREDIT,
    TRANSACTION_TYPE_SWAP_DEBIT,
    TRANSACTION_TYPE_TOPUP,
    TRANSACTION_TYPE_MEMBERSHIP_BONUS,
)
from database.connection import get_db


def _get_db_optional():
    """Return database handle or None if not connected (test-friendly)."""
    try:
        return get_db()
    except RuntimeError:
        return None


# A standalone MongoDB server (local development) refuses transactions with
# IllegalOperation: "Transaction numbers are only allowed on a replica set
# member or mongos". Only then do credit changes fall back to separate writes.
_TRANSACTIONS_UNSUPPORTED_CODE = 20


def _transactions_unsupported(exc: Exception) -> bool:
    return (
        isinstance(exc, OperationFailure)
        and exc.code == _TRANSACTIONS_UNSUPPORTED_CODE
        and "Transaction numbers" in str(exc)
    )


async def _with_transaction(client, work, fallback):
    """Run work(session) in one MongoDB transaction and return its result.

    with_transaction retries a transaction that hit a transient error, and
    retries a commit whose outcome was unknown, without running the work
    twice. Only when the server has no transactions at all does this run
    fallback() instead. Any other error, including the work's own
    ValueError (unknown user, not enough credits), is raised as is, so a
    failed or uncertain transaction is never repeated as separate writes.
    """
    try:
        async with await client.start_session() as session:
            return await session.with_transaction(work)
    except OperationFailure as exc:
        if not _transactions_unsupported(exc):
            raise
    return await fallback()


# ---- balance and ledger writes for add_credits / deduct_credits -----------------
#
# The balance only ever changes with one atomic write ($inc), never by reading
# it and writing it back, so changes at the same moment can't overwrite each
# other, and a charge only goes through while the balance covers it.
#
# Each change has an operation id. In a transaction the balance write and the
# ledger entry commit together. Without transactions (a standalone server),
# the balance write also stores the ledger entry on the user under
# `pending_ledger`, in the same atomic write; the entry is then written to the
# ledger and removed from pending. If that second step fails, the change still
# stands (the money has moved, so nothing retries it) and the pending entry is
# written by the user's next credit change or balance check. The balance always
# equals the starting balance plus the ledger plus anything pending.
#
# A change tied to something that must happen only once (a swap's payout or
# hold, a refund, a top-up, a monthly bonus) carries a reference. The reference
# goes onto the user in the same atomic write, and the write only matches while
# it isn't there yet, so the change is made at most once however many times,
# or however concurrently, it's attempted.


class _AlreadyApplied(Exception):
    """The change's reference is already on the user: it was made before."""


def _ledger_entry(
    user_id: str,
    amount: float,
    transaction_type: str,
    description: str,
    reference_id: Optional[str] = None,
) -> Dict[str, Any]:
    entry = {
        "operation_id": str(uuid4()),
        "user_id": user_id,
        "amount": amount,
        "type": transaction_type,
        "description": description,
        "created_at": datetime.now().isoformat(),
    }
    if reference_id:
        entry["reference_id"] = reference_id
    return entry


async def _change_balance(
    db,
    user_id: str,
    delta: float,
    required: Optional[float] = None,
    session=None,
    pending=None,
    reference: Optional[str] = None,
) -> float:
    """Add delta to the balance in one atomic write and return the new balance.

    With `required`, the write only matches while the balance is at least that
    much. With `pending`, the ledger entry is stored on the user in the same
    write. With `reference`, the write only matches while the reference isn't
    on the user yet, and adds it; raises _AlreadyApplied if it was there.
    """
    users = db["users"]
    id_filter = _user_filter(user_id)
    query = dict(id_filter)
    if required is not None:
        query["credits"] = {"$gte": required}
    if reference is not None:
        query["applied_credit_refs"] = {"$ne": reference}
    update: Dict[str, Any] = {"$inc": {"credits": delta}}
    push: Dict[str, Any] = {}
    if pending is not None:
        push["pending_ledger"] = pending
    if reference is not None:
        push["applied_credit_refs"] = reference
    if push:
        update["$push"] = push
    doc = await users.find_one_and_update(
        query, update, return_document=ReturnDocument.AFTER, session=session
    )
    if doc is None:
        user = await users.find_one(id_filter, session=session)
        if not user:
            raise ValueError(f"User {user_id} not found")
        if reference is not None and reference in (user.get("applied_credit_refs") or []):
            raise _AlreadyApplied(float(user.get("credits", 0.0)))
        raise ValueError(
            f"Insufficient credits. Current balance: {user.get('credits', 0.0)}, required: {required}"
        )
    return float(doc.get("credits", 0.0))


async def _write_ledger_entry(db, entry: Dict[str, Any], session=None) -> None:
    """Insert the entry unless its operation is already in the ledger."""
    transactions = db["transactions"]
    if await transactions.find_one({"operation_id": entry["operation_id"]}, session=session):
        return
    reference = entry.get("reference_id")
    if reference and await transactions.find_one({"reference_id": reference}, session=session):
        return  # this reference is already recorded (one entry per reference)
    try:
        await transactions.insert_one(dict(entry), session=session)
    except DuplicateKeyError:
        # Written at the same moment by another call settling the same entry.
        pass


async def _settle_pending(db, user_id: str, entry: Dict[str, Any]) -> None:
    await _write_ledger_entry(db, entry)
    await db["users"].update_one(
        _user_filter(user_id),
        {"$pull": {"pending_ledger": {"operation_id": entry["operation_id"]}}},
    )


async def flush_pending_ledger(db, user_id: str) -> int:
    """Write any ledger entries left pending by an interrupted change. Returns
    how many were pending. Safe to run any number of times."""
    user = await db["users"].find_one(_user_filter(user_id))
    pending = list((user or {}).get("pending_ledger") or [])
    for entry in pending:
        await _settle_pending(db, user_id, entry)
    return len(pending)


async def _ensure_reference_recorded(db, user_id: str, entry: Dict[str, Any], session=None) -> None:
    """For a change already made: write its ledger entry if it's in neither
    the ledger nor pending (left out by an older version of this code)."""
    reference = entry["reference_id"]
    if await db["transactions"].find_one({"reference_id": reference}, session=session):
        return
    user = await db["users"].find_one(_user_filter(user_id), session=session)
    if any(e.get("reference_id") == reference for e in (user or {}).get("pending_ledger") or []):
        return
    try:
        await _write_ledger_entry(db, entry, session=session)
    except DuplicateKeyError:
        pass  # recorded at the same moment by another call


async def _apply_credit_change(
    db, user_id: str, delta: float, entry: Dict[str, Any], required: Optional[float] = None
) -> float:
    """Change the balance and record the ledger entry, as one transaction where
    the server supports it, else with the pending-entry fallback above. A change
    with a reference that was already made returns the balance unchanged."""
    reference = entry.get("reference_id")

    async def in_transaction(session):
        try:
            balance = await _change_balance(
                db, user_id, delta, required, session=session, reference=reference
            )
        except _AlreadyApplied as done:
            await _ensure_reference_recorded(db, user_id, entry, session=session)
            return done.args[0]
        await _write_ledger_entry(db, entry, session=session)
        return balance

    async def without_transaction():
        print(
            "WARNING: MongoDB transactions not available (standalone server). "
            "Changing credits without a transaction."
        )
        try:
            await flush_pending_ledger(db, user_id)
        except Exception as exc:
            print(f"WARNING: could not write pending ledger entries for {user_id}: {exc}")
        try:
            balance = await _change_balance(
                db, user_id, delta, required, pending=entry, reference=reference
            )
        except _AlreadyApplied as done:
            await _ensure_reference_recorded(db, user_id, entry)
            return done.args[0]
        try:
            await _settle_pending(db, user_id, entry)
        except Exception as exc:
            # The credits have moved; the entry stays pending and is written
            # by this user's next credit change or balance check.
            print(f"WARNING: ledger entry for {user_id} left pending: {exc}")
        return balance

    return await _with_transaction(db.client, in_transaction, without_transaction)


def _convert_id(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Convert MongoDB _id to id for API compatibility."""
    if doc is None:
        return None
    if "_id" in doc:
        doc["id"] = str(doc["_id"])
        del doc["_id"]
    return doc


async def _record_transaction(
    user_id: str,
    amount: float,
    transaction_type: str,
    description: str = "",
    session: Optional[AsyncIOMotorClientSession] = None,
    reference_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Record a transaction in the transaction history.

    Args:
        user_id: The ID of the user involved in the transaction
        amount: The credit amount (positive for additions, will be used as-is)
        transaction_type: Type of transaction (use constants from utils.constants)
        description: Optional description of the transaction
        session: Optional MongoDB session for transactions

    Returns:
        The created transaction dictionary with id, timestamps, etc.
    """
    db = get_db()
    transactions_collection = db["transactions"]

    transaction = {
        "user_id": user_id,
        "amount": amount,
        "type": transaction_type,
        "description": description,
        "created_at": datetime.now().isoformat(),
    }
    if reference_id:
        # Ties the transaction to what caused it, so a retry can tell it already happened
        transaction["reference_id"] = reference_id

    if session:
        result = await transactions_collection.insert_one(transaction, session=session)
    else:
        result = await transactions_collection.insert_one(transaction)

    transaction["_id"] = result.inserted_id
    return _convert_id(transaction)


def _user_filter(user_id: str) -> Dict[str, Any]:
    try:
        return {"_id": ObjectId(user_id)}
    except Exception:
        return {"id": user_id}


async def ensure_credit_indexes() -> None:
    """Create indexes on the transactions collection (idempotent)."""
    try:
        await get_db()["transactions"].create_index(
            "reference_id",
            unique=True,
            partialFilterExpression={"reference_id": {"$type": "string"}},
        )
        await get_db()["transactions"].create_index(
            "operation_id",
            unique=True,
            partialFilterExpression={"operation_id": {"$type": "string"}},
        )
        await get_db()["credit_followups"].create_index("reference_id", unique=True)
    except Exception as exc:
        print(f"[credit_service] ensure_credit_indexes failed (non-fatal): {exc}")


async def add_credits_once(
    user_id: str,
    amount: float,
    reference_id: str,
    transaction_type: str = TRANSACTION_TYPE_CREDIT_ADD,
    description: Optional[str] = None,
) -> float:
    """Add credits for something that must only ever pay out once.

    The balance and the reference go into the user document in one atomic
    write, so the reference being there means the credits were added (see the
    notes above _AlreadyApplied).

    Safe to call any number of times with the same reference_id. Returns the
    user's balance.
    """
    db = _get_db_optional()
    if db is None:
        # Graceful fallback for test environments without a live DB, as in add_credits
        return amount
    entry = _ledger_entry(
        user_id,
        amount,
        transaction_type,
        description or f"Added {amount} credits to account",
        reference_id=reference_id,
    )
    return await _apply_credit_change(db, user_id, amount, entry)


async def refund_credits(
    user_id: str,
    amount: float,
    description: str = None,
    transaction_type: str = TRANSACTION_TYPE_CREDIT_ADD,
    reference_id: Optional[str] = None,
) -> float:
    """Alias for add_credits used by tests and callers expecting a refund helper.

    This keeps backwards compatibility with existing tests that patch
    credit_service.refund_credits while still using the add_credits implementation
    under the hood. With a reference_id the refund is made at most once
    (see add_credits_once).
    """
    if reference_id:
        return await add_credits_once(
            user_id=user_id,
            amount=amount,
            reference_id=reference_id,
            transaction_type=transaction_type,
            description=description,
        )
    return await add_credits(
        user_id=user_id,
        amount=amount,
        transaction_type=transaction_type,
        description=description,
        reference_id=reference_id,
    )


async def has_transaction_with_reference(reference_id: str) -> bool:
    """Whether a credit transaction with this reference_id has been recorded."""
    db = get_db()
    found = await db["transactions"].find_one({"reference_id": reference_id})
    return found is not None


async def credit_reference_applied(user_id: str, reference_id: str) -> bool:
    """Whether credits tied to this reference were added to the user's balance
    (see add_credits_once), even if the call that added them reported an error."""
    db = get_db()
    user = await db["users"].find_one(
        {**_user_filter(user_id), "applied_credit_refs": reference_id}
    )
    return user is not None


async def get_user_balance(user_id: str) -> float:
    """Calculate user's current balance from transaction history.

    This function recalculates the balance by summing all transactions
    for the user. It's useful for integrity checks, but for performance,
    the user's credits field should be used as the source of truth.

    Args:
        user_id: The ID of the user whose balance to calculate

    Returns:
        The calculated balance from all transactions

    Raises:
        ValueError: If the user doesn't exist
    """
    from services.user_service import get_user_by_id

    # First check if user exists
    user = await get_user_by_id(user_id)
    if not user:
        raise ValueError(f"User {user_id} not found")

    # Calculate balance from transactions using MongoDB aggregation
    db = get_db()
    try:
        await flush_pending_ledger(db, user_id)
    except Exception as exc:
        print(f"WARNING: could not write pending ledger entries for {user_id}: {exc}")
    transactions_collection = db["transactions"]

    pipeline = [
        {"$match": {"user_id": user_id}},
        {
            "$group": {
                "_id": None,
                "balance": {
                    "$sum": {
                        "$cond": [
                            {
                                "$in": [
                                    "$type",
                                    [
                                        TRANSACTION_TYPE_CREDIT_ADD,
                                        TRANSACTION_TYPE_SWAP_CREDIT,
                                        TRANSACTION_TYPE_ITEM_UPLOAD,
                                        TRANSACTION_TYPE_TOPUP,
                                        TRANSACTION_TYPE_MEMBERSHIP_BONUS,
                                    ],
                                ]
                            },
                            "$amount",
                            {"$multiply": ["$amount", -1]},
                        ]
                    }
                },
            }
        },
    ]

    cursor = transactions_collection.aggregate(pipeline)
    result = await cursor.to_list(length=1)

    if result and result[0].get("balance") is not None:
        return float(result[0]["balance"])
    return 0.0


async def add_credits(
    user_id: str,
    amount: float,
    transaction_type: str = TRANSACTION_TYPE_CREDIT_ADD,
    description: str = None,
    reference_id: Optional[str] = None,
) -> float:
    """Add credits to user account and return new balance.

    The balance changes in one atomic write and the change is recorded in the
    transaction ledger (see _apply_credit_change).

    Args:
        user_id: The ID of the user receiving credits
        amount: The amount of credits to add (must be positive)
        transaction_type: Type of transaction (defaults to TRANSACTION_TYPE_CREDIT_ADD)
        description: Optional description of why credits were added

    Returns:
        The new credit balance after the addition

    Raises:
        ValueError: If the user doesn't exist
    """
    if reference_id:
        # Tied to something that must only pay out once (see add_credits_once).
        return await add_credits_once(
            user_id=user_id,
            amount=amount,
            reference_id=reference_id,
            transaction_type=transaction_type,
            description=description,
        )

    # Use default description if not provided
    if description is None:
        description = f"Added {amount} credits to account"

    db = _get_db_optional()
    if db is None:
        # Graceful fallback for test environments without a live DB
        return amount
    entry = _ledger_entry(user_id, amount, transaction_type, description)
    return await _apply_credit_change(db, user_id, amount, entry)


async def deduct_credits(
    user_id: str,
    amount: float,
    transaction_type: str = TRANSACTION_TYPE_CREDIT_DEDUCT,
    description: str = None,
    reference_id: Optional[str] = None,
) -> float:
    """Deduct credits from user account and return new balance.

    The deduction is one atomic write that only goes through while the balance
    covers it, and is recorded in the transaction ledger (see _apply_credit_change).

    Args:
        user_id: The ID of the user whose credits are being deducted
        amount: The amount of credits to deduct (must be positive)
        transaction_type: Type of transaction (defaults to TRANSACTION_TYPE_CREDIT_DEDUCT)
        description: Optional description of why credits were deducted
        reference_id: Ties the deduction to something that must only be charged
            once; a repeat with the same reference changes nothing

    Returns:
        The new credit balance after the deduction

    Raises:
        ValueError: If the user doesn't exist or has insufficient credits
    """
    # Use default description if not provided
    if description is None:
        description = f"Deducted {amount} credits from account"

    db = _get_db_optional()
    if db is None:
        # Graceful fallback for test environments without a live DB
        return 0.0
    entry = _ledger_entry(user_id, amount, transaction_type, description, reference_id=reference_id)
    return await _apply_credit_change(db, user_id, -amount, entry, required=amount)


async def get_user_transactions(user_id: str) -> List[Dict[str, Any]]:
    """Get all transactions for a user, sorted by date (newest first).

    Args:
        user_id: The ID of the user whose transactions to retrieve

    Returns:
        A list of transaction dictionaries, sorted by creation date (newest first)
    """
    db = get_db()
    try:
        await flush_pending_ledger(db, user_id)
    except Exception as exc:
        print(f"WARNING: could not write pending ledger entries for {user_id}: {exc}")
    transactions_collection = db["transactions"]

    cursor = transactions_collection.find({"user_id": user_id}).sort("created_at", -1)
    transactions = [_convert_id(t) for t in await cursor.to_list(length=None)]

    # Changes whose ledger entry is still pending already count in the balance,
    # so they're listed too.
    written = {t.get("operation_id") for t in transactions if t.get("operation_id")}
    user = await db["users"].find_one(_user_filter(user_id))
    pending = [
        dict(e)
        for e in (user or {}).get("pending_ledger") or []
        if e.get("operation_id") not in written
    ]
    if pending:
        transactions = sorted(
            transactions + pending, key=lambda t: t.get("created_at") or "", reverse=True
        )
    return transactions


async def sync_user_credits_from_transactions(user_id: str) -> float:
    """Recalculate and update user's credits from all transactions.

    This function is useful for data integrity checks or fixing discrepancies
    between the user's credits field and the transaction history. It recalculates
    the balance from all transactions and updates the user's credits field to match.

    Use this function if you suspect the user's credits field is out of sync
    with the transaction history (e.g., after a crash or data corruption).

    Args:
        user_id: The ID of the user whose credits to sync

    Returns:
        The recalculated balance that was written to the user's credits field

    Raises:
        ValueError: If the user doesn't exist
    """
    from services.user_service import get_user_by_id, update_user

    user = await get_user_by_id(user_id)
    if not user:
        raise ValueError(f"User {user_id} not found")

    # Calculate balance from transactions
    calculated_balance = await get_user_balance(user_id)

    # Update user's credits field to match calculated balance
    await update_user(user_id, {"credits": calculated_balance})

    return calculated_balance
