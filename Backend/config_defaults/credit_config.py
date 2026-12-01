"""Credit economy and membership tier configuration.

Single source of truth for credit values, listing pricing bands,
top-up packs, and membership tier definitions. Keep numbers here
so routes/services read from one place.
"""

# Credit peg (informational; used by clients for display)
CREDIT_PEG_USD = 2.0

# Flat earning rates
CREDITS_PER_UPLOAD = 1.0
CREDITS_PER_COMPLETED_SWAP = 1.0

# Credit listing band (in credits)
CREDIT_LISTING_MIN = 1
CREDIT_LISTING_MAX = 15

# Money listing cap (USD)
MONEY_LISTING_MIN = 1.0
MONEY_LISTING_MAX = 75.0

# Listing type identifiers
LISTING_TYPE_CREDITS = "credits"
LISTING_TYPE_MONEY = "money"
LISTING_TYPE_BOTH = "both"
LISTING_TYPES = {LISTING_TYPE_CREDITS, LISTING_TYPE_MONEY, LISTING_TYPE_BOTH}

# Listing types that touch cash (gated to top tier)
CASH_LISTING_TYPES = {LISTING_TYPE_MONEY, LISTING_TYPE_BOTH}

# Membership tier identifiers
TIER_SWAPPER = "swapper"
TIER_CURATOR = "curator"
TIER_CIRCLE = "circle"

# Unlimited sentinel (None means no cap)
UNLIMITED = None

# Tier definitions. Read-only.
MEMBERSHIP_TIERS = {
    TIER_SWAPPER: {
        "id": TIER_SWAPPER,
        "name": "Swapper",
        "price_usd": 0.0,
        "listing_cap": 10,
        "monthly_swap_request_cap": 10,
        "monthly_bonus_credits": 0.0,
        "can_list_for_money": False,
    },
    TIER_CURATOR: {
        "id": TIER_CURATOR,
        "name": "Curator",
        "price_usd": 5.99,
        "listing_cap": 25,
        "monthly_swap_request_cap": UNLIMITED,
        "monthly_bonus_credits": 3.0,
        "can_list_for_money": False,
    },
    TIER_CIRCLE: {
        "id": TIER_CIRCLE,
        "name": "Circle",
        "price_usd": 11.99,
        "listing_cap": UNLIMITED,
        "monthly_swap_request_cap": UNLIMITED,
        "monthly_bonus_credits": 6.0,
        "can_list_for_money": True,
    },
}

PAID_TIERS = {TIER_CURATOR, TIER_CIRCLE}


def get_tier(tier_id):
    """Return tier definition; falls back to Swapper for unknown values."""
    return MEMBERSHIP_TIERS.get(tier_id) or MEMBERSHIP_TIERS[TIER_SWAPPER]


# Credit top-up packs. Available to all tiers.
CREDIT_PACKS = {
    "small": {"id": "small", "credits": 5, "price_usd": 7.99},
    "medium": {"id": "medium", "credits": 15, "price_usd": 21.99},
    "large": {"id": "large", "credits": 30, "price_usd": 39.99},
}


def get_pack(pack_id):
    """Return credit pack definition or None if unknown."""
    return CREDIT_PACKS.get(pack_id)


__all__ = [
    "CREDIT_PEG_USD",
    "CREDITS_PER_UPLOAD",
    "CREDITS_PER_COMPLETED_SWAP",
    "CREDIT_LISTING_MIN",
    "CREDIT_LISTING_MAX",
    "MONEY_LISTING_MIN",
    "MONEY_LISTING_MAX",
    "LISTING_TYPE_CREDITS",
    "LISTING_TYPE_MONEY",
    "LISTING_TYPE_BOTH",
    "LISTING_TYPES",
    "CASH_LISTING_TYPES",
    "TIER_SWAPPER",
    "TIER_CURATOR",
    "TIER_CIRCLE",
    "MEMBERSHIP_TIERS",
    "PAID_TIERS",
    "UNLIMITED",
    "get_tier",
    "CREDIT_PACKS",
    "get_pack",
]
