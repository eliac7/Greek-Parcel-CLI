from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

UNKNOWN_DATETIME = datetime(1970, 1, 1, 0, 0)


def normalize_datetime(value: datetime) -> datetime:
    """Normalize a datetime to a naive local datetime for consistent sorting/display."""
    if value.tzinfo is None:
        return value
    return value.astimezone().replace(tzinfo=None)


def parse_iso_datetime(value: Optional[str]) -> datetime:
    """Parse an ISO timestamp, returning UNKNOWN_DATETIME on failure."""
    if not value:
        return UNKNOWN_DATETIME
    try:
        return normalize_datetime(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except (ValueError, AttributeError, TypeError):
        return UNKNOWN_DATETIME


def parse_datetime(value: Optional[str], formats: Iterable[str]) -> datetime:
    """Try each strptime format in order, returning UNKNOWN_DATETIME on failure."""
    text = str(value or "").strip()
    if not text:
        return UNKNOWN_DATETIME
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return UNKNOWN_DATETIME


@dataclass
class Location:
    datetime: datetime
    location: str
    description: str

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "datetime": self.datetime.isoformat(),
            "location": self.location,
            "description": self.description,
        }


@dataclass
class Package:
    found: bool = False
    courier_name: str = ""
    locations: List[Location] = field(default_factory=list)
    delivered: bool = False

    def sort_locations(self) -> None:
        """Sort tracking events chronologically (oldest first)."""
        self.locations.sort(key=lambda loc: loc.datetime)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "found": self.found,
            "courier_name": self.courier_name,
            "delivered": self.delivered,
            "locations": [loc.to_dict() for loc in self.locations],
        }
