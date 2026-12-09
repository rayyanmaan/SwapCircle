"""One-time migration for Sizes: free-text item sizes move onto the fixed lists.

Each item's size is mapped onto the list for its category
(config_defaults/sizes.py):
  - letter sizes: common spellings such as "small", "s" or "sm" become S,
    "medium" becomes M, "extra large" or "x-large" becomes XL, "2xl" XXL;
  - shoes: a whole number from 35 to 47, with or without "EU", becomes
    "EU <n>";
  - accessories: always "One size", the only size on that list.
Anything it can't map, and any item whose category isn't on the list, is set
to "Other". The item is marked `size_migrated` and the original text is
kept in `size_migrated_from`.

Each owner with items newly set to "Other" gets one in-app notification
asking them to update the size. The notification is recorded on the items
(`size_other_notified_at`), so it is sent once.

Safe to run twice: an item already on its list, or already migrated to
"Other", is left alone, each update is guarded on the size it read, and
owners already notified are not notified again.

The dry run only reads. The script opens its own connection (no fallback to
another host, no index creation), unlike the app's connect_db.

    cd Backend
    python -m scripts.migrate_item_sizes --dry-run
    python -m scripts.migrate_item_sizes
"""

import argparse
import asyncio
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from config_defaults.sizes import OTHER_SIZE, SIZE_GROUPS, size_group_for

EVENT_TYPE = "size_update_needed"

_LETTER_SPELLINGS = {
    "XS": {"xs", "xsmall", "extrasmall", "xsm"},
    "S": {"s", "small", "sm", "sml"},
    "M": {"m", "medium", "med", "md"},
    "L": {"l", "large", "lg", "lrg"},
    "XL": {"xl", "xlarge", "extralarge"},
    "XXL": {"xxl", "2xl", "xxlarge", "2xlarge", "extraextralarge"},
}
_LETTER_LOOKUP = {
    spelling: size for size, spellings in _LETTER_SPELLINGS.items() for spelling in spellings
}
_SHOE = re.compile(r"^(?:eu|size|eur)?\s*(\d{2})\s*(?:eu|eur)?$")


def map_size(category: Optional[str], size: Any) -> str:
    """The listed size for this free-text size, or "Other"."""
    group = size_group_for(category)
    if group is None:
        return OTHER_SIZE
    allowed = SIZE_GROUPS[group]
    if group == "accessories":
        return allowed[0]
    text = str(size or "").strip()
    if text in allowed:
        return text
    lowered = text.lower()
    if group == "shoes":
        match = _SHOE.match(lowered)
        if match:
            candidate = f"EU {int(match.group(1))}"
            if candidate in allowed:
                return candidate
        return OTHER_SIZE
    key = re.sub(r"[\s\-_.]", "", lowered)
    return _LETTER_LOOKUP.get(key, OTHER_SIZE)


def notification_text(titles: List[str]) -> str:
    names = [t or "your item" for t in titles]
    if len(names) == 1:
        joined = names[0]
    else:
        joined = ", ".join(names[:-1]) + " and " + names[-1]
    return f"Please update the size on {joined} so buyers can find it."


def _needs_mapping(item: Dict[str, Any]) -> bool:
    size = item.get("size")
    if size == OTHER_SIZE and item.get("size_migrated") is True:
        return False
    group = size_group_for(item.get("category"))
    return group is None or size not in SIZE_GROUPS[group]


async def migrate(db, dry_run: bool = False, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Map item sizes onto the lists and notify owners of "Other" items.

    Returns one row per item that was (or, in a dry run, would be) changed,
    and one row per owner who was (or would be) notified.
    """
    now = now or datetime.now()
    items = db["items"]
    rows: List[Dict[str, Any]] = []
    changed = 0

    for item in await items.find({}).to_list(length=None):
        if not _needs_mapping(item):
            continue
        new_size = map_size(item.get("category"), item.get("size"))
        rows.append(
            {
                "id": str(item.get("_id")),
                "title": item.get("title"),
                "owner_id": item.get("owner_id"),
                "category": item.get("category"),
                "from": item.get("size"),
                "to": new_size,
            }
        )
        if dry_run:
            continue
        result = await items.update_one(
            {"_id": item["_id"], "size": item.get("size")},
            {
                "$set": {
                    "size": new_size,
                    "size_migrated": True,
                    "size_migrated_from": item.get("size"),
                }
            },
        )
        changed += result.modified_count

    # Owners to notify: items on "Other" from this script, not yet notified.
    # In a dry run the "Other" rows above haven't been written yet.
    pending = await items.find(
        {
            "size": OTHER_SIZE,
            "size_migrated": True,
            "size_other_notified_at": {"$exists": False},
        }
    ).to_list(length=None)
    if dry_run:
        pending += [
            {"_id": row["id"], "title": row["title"], "owner_id": row["owner_id"]}
            for row in rows
            if row["to"] == OTHER_SIZE
        ]

    by_owner: Dict[str, List[Dict[str, Any]]] = {}
    for item in pending:
        if item.get("owner_id"):
            by_owner.setdefault(item["owner_id"], []).append(item)

    notified: List[Dict[str, Any]] = []
    for owner_id, owner_items in by_owner.items():
        if not dry_run:
            owner_items = await _claim_items(items, owner_items, now)
            if not owner_items:
                continue
        titles = [it.get("title") for it in owner_items]
        message = notification_text(titles)
        notified.append({"owner_id": owner_id, "items": len(owner_items), "message": message})
        if dry_run:
            continue
        try:
            await db["notifications"].insert_one(
                {
                    "user_id": owner_id,
                    "event_type": EVENT_TYPE,
                    "request_id": None,
                    "item_id": str(owner_items[0]["_id"]),
                    "item_ids": [str(it["_id"]) for it in owner_items],
                    "message": message,
                    "read": False,
                    "created_at": now.isoformat(),
                }
            )
        except Exception:
            # Give the items back so the next run notifies this owner.
            for it in owner_items:
                await items.update_one(
                    {"_id": it["_id"]}, {"$unset": {"size_other_notified_at": ""}}
                )
            raise

    return {"items": rows, "changed": changed, "notified": notified}


async def _claim_items(items, owner_items, now) -> List[Dict[str, Any]]:
    """Mark these items notified; return the ones this run claimed."""
    claimed = []
    for it in owner_items:
        result = await items.update_one(
            {
                "_id": it["_id"],
                "size": OTHER_SIZE,
                "size_other_notified_at": {"$exists": False},
            },
            {"$set": {"size_other_notified_at": now.isoformat()}},
        )
        if result.modified_count:
            claimed.append(it)
    return claimed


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
    print(f"Migration item sizes: {mode}")
    print(f"Database: {settings.database_name} at {host}")
    print(f"Items to change: {len(summary['items'])}")
    for row in summary["items"]:
        print(
            f"  {row['id']}  {row['title']!r}  category={row['category']}  "
            f"{row['from']!r} -> {row['to']!r}  owner={row['owner_id']}"
        )
    print(f"Owners to notify: {len(summary['notified'])}")
    for row in summary["notified"]:
        print(f"  owner={row['owner_id']}  items={row['items']}  {row['message']!r}")
    if not dry_run:
        print(f"Items changed: {summary['changed']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--dry-run", action="store_true", help="list what would change, change nothing"
    )
    asyncio.run(_main(parser.parse_args().dry_run))
