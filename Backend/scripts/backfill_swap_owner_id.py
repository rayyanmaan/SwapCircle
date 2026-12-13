"""One-time backfill for Completed swaps on profiles: owner_id on old swap requests.

A profile counts and lists completed swaps where the person was the buyer
(`requester_id`) or the owner (`owner_id`). New swap requests store the item's
owner when they are created; older ones have `owner_id` missing or null. This
script copies the owner from the request's item.

An item's owner never changes (completing a swap marks the item swapped but
keeps its owner_id), so the item's owner now is the owner at the time of the
swap.

Requests are skipped, and listed for a manual check, when:
  - the item no longer exists, or has no owner;
  - the item's owner isn't a single id (a list, a number, blank text), which
    would match the wrong people once copied;
  - the item's owner is the buyer on the request, compared as ids so letter
    case doesn't matter, which can't be right.

The owner is saved in its stored form (an ObjectId-style id in lowercase),
the form profiles look it up by.

It only sets `owner_id` on swap request documents. It never touches credits,
balances, transactions, items or statuses. Safe to run twice: each update is
guarded on owner_id still being missing or null, and a second run finds
nothing to change.

The dry run only reads. The script opens its own connection (no fallback to
another host, no index creation), unlike the app's connect_db.

    cd Backend
    python -m scripts.backfill_swap_owner_id --dry-run
    python -m scripts.backfill_swap_owner_id
"""

import argparse
import asyncio
from typing import Any, Dict, List, Optional

from bson import ObjectId

# Matches owner_id missing or stored as null.
NO_OWNER = {"owner_id": None}


def _canonical_id(value: Any) -> Any:
    """A user id in its stored form: an ObjectId-style id in lowercase, the
    form profiles look owners up by. Any other id is kept as written."""
    try:
        return str(ObjectId(value))
    except Exception:
        return value


def _same_id(a: Any, b: Any) -> bool:
    """Two user ids name the same person (ObjectId-style ids in any case)."""
    return _canonical_id(a) == _canonical_id(b)


async def _find_item(db, item_id: Optional[str]) -> Optional[Dict[str, Any]]:
    if not item_id:
        return None
    try:
        return await db["items"].find_one({"_id": ObjectId(item_id)})
    except Exception:
        return await db["items"].find_one({"id": item_id})


async def backfill(db, dry_run: bool = False) -> Dict[str, Any]:
    """Set owner_id on swap requests that don't have one.

    Returns how many requests were found and changed, one row per request
    that was (or, in a dry run, would be) changed, and the requests skipped
    with a reason.
    """
    collection = db["swap_requests"]
    candidates = await collection.find(NO_OWNER).to_list(length=None)

    rows: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    changed = 0
    for doc in candidates:
        item = await _find_item(db, doc.get("item_id"))
        owner_id = (item or {}).get("owner_id")
        row = {
            "id": str(doc.get("_id")),
            "status": doc.get("status"),
            "item_id": doc.get("item_id"),
            "item_title": (item or {}).get("title"),
            "requester_id": doc.get("requester_id"),
            "owner_id": owner_id,
        }

        if item is None:
            skipped.append({**row, "reason": "item not found"})
            continue
        if owner_id is None or owner_id == "":
            skipped.append({**row, "reason": "item has no owner"})
            continue
        if not isinstance(owner_id, str) or not owner_id.strip():
            skipped.append({**row, "reason": "item owner is not a valid id"})
            continue
        if _same_id(owner_id, doc.get("requester_id")):
            skipped.append({**row, "reason": "item owner is the buyer"})
            continue

        # Saved in the form profiles look it up by.
        owner_id = _canonical_id(owner_id)
        row["owner_id"] = owner_id
        rows.append(row)
        if dry_run:
            continue
        result = await collection.update_one(
            {"_id": doc["_id"], **NO_OWNER},
            {"$set": {"owner_id": owner_id}},
        )
        changed += result.modified_count

    return {"found": len(candidates), "changed": changed, "requests": rows, "skipped": skipped}


async def _main(dry_run: bool) -> None:
    from motor.motor_asyncio import AsyncIOMotorClient

    from config_defaults.settings import settings

    options: Dict[str, Any] = {"serverSelectionTimeoutMS": 10000}
    if settings.mongodb_tls and not settings.mongodb_uri.startswith("mongodb+srv://"):
        options["tls"] = True
    client = AsyncIOMotorClient(settings.mongodb_uri, **options)
    try:
        await client.admin.command("ping")
        summary = await backfill(client[settings.database_name], dry_run=dry_run)
    finally:
        client.close()

    host = settings.mongodb_uri.split("@")[-1]
    mode = "DRY RUN (read only, nothing changed)" if dry_run else "APPLIED"
    print(f"Backfill swap request owner_id: {mode}")
    print(f"Database: {settings.database_name} at {host}")
    print(f"Requests without an owner: {summary['found']}")
    print(f"To set: {len(summary['requests'])}")
    for row in summary["requests"]:
        print(
            f"  {row['id']}  status={row['status']}  item={row['item_id']} ({row['item_title']})  "
            f"buyer={row['requester_id']}  owner -> {row['owner_id']}"
        )
    print(f"Skipped (check by hand): {len(summary['skipped'])}")
    for row in summary["skipped"]:
        print(
            f"  {row['id']}  status={row['status']}  item={row['item_id']} ({row['item_title']})  "
            f"buyer={row['requester_id']}  reason: {row['reason']}"
        )
    if not dry_run:
        print(f"Requests changed: {summary['changed']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--dry-run", action="store_true", help="list what would change, change nothing"
    )
    asyncio.run(_main(parser.parse_args().dry_run))
