import re
from typing import Dict, List, Optional, Pattern

from greek_parcel.trackers.acs import ACSTracker
from greek_parcel.trackers.base import CourierTracker
from greek_parcel.trackers.boxnow import BoxNowTracker
from greek_parcel.trackers.courier_center import CourierCenterTracker
from greek_parcel.trackers.easymail import EasyMailTracker
from greek_parcel.trackers.elta import EltaTracker
from greek_parcel.trackers.geniki import GenikiTracker
from greek_parcel.trackers.http import HttpClient
from greek_parcel.trackers.skroutz import SkroutzTracker
from greek_parcel.trackers.speedex import SpeedexTracker

_TRACKER_CLASSES = (
    ACSTracker,
    BoxNowTracker,
    CourierCenterTracker,
    EasyMailTracker,
    EltaTracker,
    GenikiTracker,
    SkroutzTracker,
    SpeedexTracker,
)

# Single source of truth: registry keys and detection patterns come from the
# tracker classes themselves, so adding a courier requires one class + one entry.
_TRACKER_REGISTRY: Dict[str, type[CourierTracker]] = {
    cls.name: cls for cls in _TRACKER_CLASSES
}

_COMPILED_PATTERNS: Dict[str, List[Pattern[str]]] = {
    name: [re.compile(pattern) for pattern in cls.patterns]
    for name, cls in _TRACKER_REGISTRY.items()
}


def canonical_courier_name(courier_name: str) -> Optional[str]:
    """Return the registry key for a courier name (case-insensitive), if known."""
    name = (courier_name or "").strip().lower()
    return name if name in _TRACKER_REGISTRY else None


def get_tracker(
    courier_name: str, http: Optional[HttpClient] = None
) -> Optional[CourierTracker]:
    """Get a tracker instance for the given courier name (case-insensitive)."""
    canonical = canonical_courier_name(courier_name)
    if canonical:
        return _TRACKER_REGISTRY[canonical](http=http)
    return None


def list_couriers() -> List[str]:
    """Get a list of all supported courier names."""
    return list(_TRACKER_REGISTRY.keys())


def identify_courier(tracking_number: str) -> List[str]:
    """Return matching couriers, preferring specific formats over generic ones."""
    cleaned_number = tracking_number.strip().upper()
    matches = [
        courier
        for courier, patterns in _COMPILED_PATTERNS.items()
        if any(pattern.fullmatch(cleaned_number) for pattern in patterns)
    ]
    specific = [c for c in matches if not _TRACKER_REGISTRY[c].generic]
    return specific or matches
