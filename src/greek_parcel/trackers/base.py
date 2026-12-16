from abc import ABC, abstractmethod
from typing import Any, Optional, Sequence

import requests
from bs4 import BeautifulSoup

from greek_parcel.core.exceptions import CourierResponseError
from greek_parcel.core.models import Location, Package
from greek_parcel.core.validation import quote_tracking_number
from greek_parcel.trackers.http import HttpClient


class CourierTracker(ABC):
    """Base class for all courier trackers.

    A concrete tracker is split into two small, independently testable parts:

    * ``fetch(tracking_number)`` performs the HTTP request(s) and returns the
      raw response (or ``None`` for a definitive "not found" HTTP status).
    * ``parse(tracking_number, response)`` turns the response into a
      :class:`Package` without performing any I/O. It returns a package with
      ``found=False`` only for a definitive courier-side "not found", and
      raises :class:`CourierResponseError` for unexpected/malformed responses.

    The base class owns everything shared: URL quoting, HTTP helpers, status
    policy, response decoding, location bookkeeping and chronological sorting.
    """

    name: str = ""
    display_name: str = ""
    patterns: Sequence[str] = ()
    generic: bool = False
    not_found_statuses: Sequence[int] = (400, 404)

    def __init__(self, http: Optional[HttpClient] = None):
        self.http = http or HttpClient()

    def track(self, tracking_number: str) -> Package:
        """Fetch, parse, normalize and sort a tracking result."""
        response = self.fetch(tracking_number)
        if response is None:
            return self.not_found_package()
        package = self.parse(tracking_number, response)
        if not package.courier_name:
            package.courier_name = self.display_name
        package.sort_locations()
        return package

    @abstractmethod
    def fetch(self, tracking_number: str) -> Optional[requests.Response]:
        """Perform the courier request(s); return None for an HTTP not-found."""

    @abstractmethod
    def parse(
        self, tracking_number: str, response: requests.Response
    ) -> Package:
        """Parse a fetched response into a Package (no network access)."""

    def not_found_package(self) -> Package:
        return Package(courier_name=self.display_name)

    def _url(self, template: str, tracking_number: str) -> str:
        return template.format(tracking=quote_tracking_number(tracking_number))

    def _request(
        self,
        method: str,
        url: str,
        *,
        not_found_statuses: Optional[Sequence[int]] = None,
        **kwargs: Any,
    ) -> Optional[requests.Response]:
        return self.http.request(
            method,
            url,
            courier=self.name,
            label=self.display_name,
            not_found_statuses=(
                self.not_found_statuses
                if not_found_statuses is None
                else not_found_statuses
            ),
            **kwargs,
        )

    def _get(self, url: str, **kwargs: Any) -> Optional[requests.Response]:
        return self._request("GET", url, **kwargs)

    def _post(self, url: str, **kwargs: Any) -> Optional[requests.Response]:
        return self._request("POST", url, **kwargs)

    def _json(self, response: requests.Response) -> Any:
        try:
            return response.json()
        except ValueError as e:
            raise CourierResponseError(
                f"{self.display_name} returned invalid JSON", e, courier=self.name
            ) from e

    @staticmethod
    def _html(response: requests.Response) -> BeautifulSoup:
        return BeautifulSoup(response.text, "html.parser")

    def _require(self, condition: Any, detail: str = "returned an unexpected response") -> None:
        if not condition:
            raise CourierResponseError(
                f"{self.display_name} {detail}", courier=self.name
            )

    def _found_package(self) -> Package:
        return Package(courier_name=self.display_name, found=True)

    def _append(
        self,
        package: Package,
        dt: Any,
        location: Any,
        description: Any,
    ) -> None:
        package.locations.append(
            Location(
                datetime=dt,
                location=str(location or ""),
                description=str(description or ""),
            )
        )

    @staticmethod
    def _mark_delivered_if_latest(package: Package, indicator: str) -> None:
        """Set delivered when the latest event matches the courier's indicator."""
        if (
            package.locations
            and indicator
            and package.locations[-1].description.strip() == indicator
        ):
            package.delivered = True
