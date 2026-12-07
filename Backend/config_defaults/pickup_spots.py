"""Where students can meet for a pickup.

Every university gets the default list unless it has its own below. A
suggestion's note covers anything more specific ("by the front desk").
"""

from typing import Dict, List, Optional

DEFAULT_PICKUP_SPOTS: List[str] = [
    "Library entrance",
    "Main building lobby",
    "Student center",
    "Residence hall lobby",
]

# University name (as stored on items and users) -> its own list of spots.
PICKUP_SPOTS_BY_UNIVERSITY: Dict[str, List[str]] = {}


def pickup_spots_for(university: Optional[str]) -> List[str]:
    """The spots for a university, or the default list."""
    if university:
        spots = PICKUP_SPOTS_BY_UNIVERSITY.get(university.strip())
        if spots:
            return list(spots)
    return list(DEFAULT_PICKUP_SPOTS)
