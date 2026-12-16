from typing import Optional

import requests

from greek_parcel.core.models import Package, parse_iso_datetime
from greek_parcel.trackers.base import CourierTracker


class SkroutzTracker(CourierTracker):
    name = "skroutz"
    display_name = "Skroutz"
    patterns = (r"^[A-Z0-9]{13}$",)
    generic = True

    def fetch(self, tracking_number: str) -> Optional[requests.Response]:
        return self._get(
            self._url("https://api.sendx.gr/user/hp/{tracking}", tracking_number)
        )

    def parse(
        self, tracking_number: str, response: requests.Response
    ) -> Package:
        data = self._json(response)
        self._require(isinstance(data, dict) and "trackingDetails" in data)
        details = data.get("trackingDetails") or []
        self._require(isinstance(details, list))

        package = self._found_package()
        for item in details:
            if not isinstance(item, dict):
                continue
            self._append(
                package,
                parse_iso_datetime(item.get("updatedAt")),
                item.get("checkpoint"),
                item.get("description"),
            )
        if data.get("deliveredAt"):
            package.delivered = True
        return package
