import re
from urllib.parse import quote

from greek_parcel.core.exceptions import InvalidTrackingNumberError

_TRACKING_NUMBER_RE = re.compile(r"^[A-Z0-9-]{4,40}$")


def normalize_tracking_number(tracking_number: str) -> str:
    """Return a canonical tracking number or raise InvalidTrackingNumberError."""
    cleaned = (tracking_number or "").strip().upper()
    if not _TRACKING_NUMBER_RE.fullmatch(cleaned):
        raise InvalidTrackingNumberError(tracking_number)
    return cleaned


def quote_tracking_number(tracking_number: str) -> str:
    """Safely quote a normalized tracking number for use in a URL path/query."""
    return quote(tracking_number, safe="")


__all__ = [
    "InvalidTrackingNumberError",
    "normalize_tracking_number",
    "quote_tracking_number",
]
