"""Campus map: named zones with approximate positions (metres on a local grid).

Positions let the Matcher agent reason about how far apart a loss and a find
happened, without needing live GPS from users.
"""

from __future__ import annotations

import math
from typing import Final

ZONES: Final[dict[str, tuple[float, float]]] = {
    "Main Gate": (0.0, 0.0),
    "Admin Block": (120.0, 60.0),
    "Library": (220.0, 140.0),
    "Academic Block A": (260.0, 40.0),
    "Academic Block B": (330.0, 90.0),
    "Labs Block": (380.0, 180.0),
    "Canteen": (180.0, 260.0),
    "Auditorium": (90.0, 200.0),
    "Sports Ground": (460.0, 320.0),
    "Boys Hostel": (560.0, 120.0),
    "Girls Hostel": (520.0, 420.0),
    "Parking": (40.0, 110.0),
    "Bus Stop": (-60.0, 30.0),
}

# Distances beyond this are treated as "far" for matching purposes.
FAR_METRES: Final[float] = 700.0


def is_known_zone(zone: str) -> bool:
    """True when the zone is one of the campus locations."""
    return zone in ZONES


def distance_metres(zone_a: str, zone_b: str) -> float:
    """Straight-line distance between two zones; unknown zones count as far."""
    if zone_a not in ZONES or zone_b not in ZONES:
        return FAR_METRES
    (ax, ay), (bx, by) = ZONES[zone_a], ZONES[zone_b]
    return math.hypot(ax - bx, ay - by)
