"""Fixed size lists for listings and saved buyer sizes.

Mirrors SIZE_GROUPS and CATEGORY_SIZE_GROUP in
Frontend/src/config/constants.js; tests/test_sizes.py checks they match.
"""
from typing import Optional

SIZE_GROUPS = {
    "tops": ["XS", "S", "M", "L", "XL", "XXL"],
    "bottoms": ["XS", "S", "M", "L", "XL", "XXL"],
    "shoes": [f"EU {n}" for n in range(35, 48)],
    "accessories": ["One size"],
}

# Listing category -> size group. Tops, Dresses, Jackets and Sweaters share
# the tops list, which is also the "tops" choice in a buyer's saved sizes.
CATEGORY_SIZE_GROUP = {
    "Tops": "tops",
    "Bottoms": "bottoms",
    "Dresses": "tops",
    "Jackets": "tops",
    "Sweaters": "tops",
    "Shoes": "shoes",
    "Accessories": "accessories",
}

# Saved buyer sizes: one choice each, any may be empty.
USER_SIZE_KEYS = ("tops", "bottoms", "shoes")

# Set only by scripts/migrate_item_sizes.py on sizes it could not map.
OTHER_SIZE = "Other"

ALL_SIZES = sorted({s for sizes in SIZE_GROUPS.values() for s in sizes})


def size_group_for(category: Optional[str]) -> Optional[str]:
    """Size group for a category, matched case-insensitively."""
    if not category:
        return None
    wanted = str(category).strip().lower()
    for name, group in CATEGORY_SIZE_GROUP.items():
        if name.lower() == wanted:
            return group
    return None


def sizes_for_category(category: Optional[str]) -> list:
    group = size_group_for(category)
    return list(SIZE_GROUPS[group]) if group else []


def listing_size_error(category: Optional[str], size: Optional[str]) -> Optional[str]:
    """Why this category/size pair can't be saved on a listing, or None."""
    group = size_group_for(category)
    if group is None:
        allowed = ", ".join(CATEGORY_SIZE_GROUP)
        return f"category must be one of: {allowed}"
    allowed_sizes = SIZE_GROUPS[group]
    if size not in allowed_sizes:
        return (
            f"size must be one of the sizes for {category}: "
            f"{', '.join(allowed_sizes)}"
        )
    return None


def user_sizes_error(sizes) -> Optional[str]:
    """Why a saved-sizes value is invalid, or None."""
    if not isinstance(sizes, dict):
        return "sizes must be an object with tops, bottoms and shoes"
    unknown = set(sizes) - set(USER_SIZE_KEYS)
    if unknown:
        return f"unknown size keys: {', '.join(sorted(unknown))}"
    for key, value in sizes.items():
        if value in (None, ""):
            continue
        if value not in SIZE_GROUPS[key]:
            return f"{key} must be one of: {', '.join(SIZE_GROUPS[key])}"
    return None


def normalize_user_sizes(sizes: dict) -> dict:
    """All three keys present; empty choices stored as None."""
    return {key: (sizes.get(key) or None) for key in USER_SIZE_KEYS}
