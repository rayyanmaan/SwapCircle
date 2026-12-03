"""One-time migration for Credit hold: old `approved` swaps become `completed`.

Before Credit hold, approving a swap paid the owner straight away and marked
the item `swapped`, so those requests are already paid out. Under the new rule
`approved` means "waiting for pickup" and shows the buyer a Got it button,
which would pay the owner a second time. This script moves the old requests
to `completed`, copying `completed_at` from `updated_at`.

Only legacy approvals are touched:
  - the request has no `approved_at` (every approval since Credit hold sets it),
  - and there is evidence it was paid out: the item is `swapped`, or the owner
    has the old "approved swap" `swap_credit` transaction for that item.
Anything else is listed as skipped, for a manual check, and left alone.

It only changes swap request documents. It never touches credits, balances,
transactions or items. Safe to run twice: each update is guarded on the same
conditions, and a second run finds nothing to change.

The dry run only reads. The script opens its own connection (no fallback to
another host, no index creation), unlike the app's connect_db.

    cd Backend
    python -m scripts.migrate_approved_swaps_to_completed --dry-run
    python -m scripts.migrate_approved_swaps_to_completed
"""

import argparse
import asyncio
from typing import Any, Dict, List, Optional

from bson import ObjectId

# Requests approved before Credit hold: approved, but without the approved_at
# marker that every new-style approval stores.
LEGACY_APPROVED = {"status": "approved", "approved_at": {"$exists": False}}

# Description the old approve route wrote on the owner's payout.
OLD_PAYOUT_PREFIX = "Credits received from approved swap of item: "


async def _find_item(db, item_id: Optional[str]) -> Optional[Dict[str, Any]]:
    if not item_id:
        return None
    try:
        return await db["items"].find_one({"_id": ObjectId(item_id)})
    except Exception:
        return await db["items"].find_one({"id": item_id})


async def _old_payout_found(db, owner_id: Optional[str], item: Optional[Dict[str, Any]]) -> bool:
    if not owner_id or not item or not item.get("title"):
        return False
    payout = await db["transactions"].find_one(
        {
            "user_id": owner_id,
            "type": "swap_credit",
            "description": OLD_PAYOUT_PREFIX + item["title"],
        }
    )
    return payout is not None


async def migrate(db, dry_run: bool = False) -> Dict[str, Any]:
    """Move legacy, already-paid `approved` swap requests to `completed`.

    Returns how many legacy approvals were found and changed, one row per
    request that would be migrated, and the requests skipped with a reason.
    """
    collection = db["swap_requests"]
    candidates = await collection.find(LEGACY_APPROVED).to_list(length=None)

    rows: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    migrated = 0
    for doc in candidates:
        item = await _find_item(db, doc.get("item_id"))
        owner_id = doc.get("owner_id") or (item or {}).get("owner_id")
        item_swapped = bool(item) and item.get("status") == "swapped"
        payout_found = await _old_payout_found(db, owner_id, item)
        row = {
            "id": str(doc.get("_id")),
            "item_id": doc.get("item_id"),
            "item_title": (item or {}).get("title"),
            "item_status": (item or {}).get("status", "deleted"),
            "requester_id": doc.get("requester_id"),
            "owner_id": owner_id,
            "credits_required": doc.get("credits_required"),
            "payout_found": payout_found,
            "completed_at": doc.get("updated_at") or doc.get("created_at"),
        }

        if not (item_swapped or payout_found):
            skipped.append({**row, "reason": "no evidence the owner was paid"})
            continue

        rows.append(row)
        if dry_run:
            continue
        result = await collection.update_one(
            {"_id": doc["_id"], **LEGACY_APPROVED},
            {"$set": {"status": "completed", "completed_at": row["completed_at"]}},
        )
        migrated += result.modified_count

    return {
        "found": len(candidates),
        "migrated": migrated,
        "requests": rows,
        "skipped": skipped,
    }


async def _main(dry_run: bool) -> None:
    from motor.motor_asyncio import AsyncIOMotorClient

    from config_defaults.settings import settings

    options: Dict[str, Any] = {"serverSelectionTimeoutMS": 10000}
    if settings.mongodb_tls and not settings.mongodb_uri.startswith("mongodb+srv://"):
        options["tls"] = True
    client = AsyncIOMotorClient(settings.mongodb_uri, **options)
    try:
        await client.admin.command("ping")
        summary = await migrate(client[settings.database_name], dry_run=dry_run)
    finally:
        client.close()

    host = settings.mongodb_uri.split("@")[-1]
    mode = "DRY RUN (read only, nothing changed)" if dry_run else "APPLIED"
    print(f"Migration approved -> completed: {mode}")
    print(f"Database: {settings.database_name} at {host}")
    print(f"Legacy approved requests found: {summary['found']}")
    print(f"To migrate: {len(summary['requests'])}")
    for row in summary["requests"]:
        print(
            f"  {row['id']}  item={row['item_id']} ({row['item_title']}, {row['item_status']})  "
            f"buyer={row['requester_id']}  owner={row['owner_id']}  "
            f"credits={row['credits_required']}  payout_found={row['payout_found']}  "
            f"completed_at={row['completed_at']}"
        )
    print(f"Skipped (needs a manual check): {len(summary['skipped'])}")
    for row in summary["skipped"]:
        print(f"  {row['id']}  item={row['item_id']} ({row['item_status']})  reason: {row['reason']}")
    if not dry_run:
        print(f"Requests changed: {summary['migrated']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--dry-run", action="store_true", help="list what would change, change nothing"
    )
    asyncio.run(_main(parser.parse_args().dry_run))
