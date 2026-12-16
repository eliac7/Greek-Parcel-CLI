"""Pure helpers for detecting status changes while watching a parcel."""

from dataclasses import dataclass
from typing import Optional

from greek_parcel.core.models import Package


@dataclass(frozen=True)
class StatusSnapshot:
    count: int
    status: str
    location: str
    delivered: bool


def snapshot_from_package(package: Package) -> Optional[StatusSnapshot]:
    """Return a comparable status snapshot, or None if the package is not found."""
    if not package.found:
        return None
    latest = package.locations[-1] if package.locations else None
    return StatusSnapshot(
        count=len(package.locations),
        status=latest.description if latest else "Unknown",
        location=latest.location if latest else "",
        delivered=bool(package.delivered),
    )


def change_message(
    previous: Optional[StatusSnapshot], current: StatusSnapshot
) -> Optional[str]:
    """Return a human-readable change message, or None if nothing changed."""
    if previous == current:
        return None
    message = f"Status changed to: {current.status}"
    if current.location:
        message += f" at {current.location}"
    if current.delivered:
        message += " (delivered)"
    return message
