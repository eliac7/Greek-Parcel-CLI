from typing import Optional

import requests

from greek_parcel.core.models import Package, parse_iso_datetime
from greek_parcel.trackers.base import CourierTracker

_EVENT_TYPES = {
    "new": "Νέα παραγγελία",
    "in-depot": "Σε αποθήκη",
    "final-destination": "Στο τελικό σημείο",
    "delivered": "Παραδόθηκε",
}


class BoxNowTracker(CourierTracker):
    name = "boxnow"
    display_name = "BoxNow"
    patterns = (r"^\d{10}$",)

    def fetch(self, tracking_number: str) -> Optional[requests.Response]:
        return self._post(
            "https://api-production.boxnow.gr/api/v1/parcels:track",
            headers={
                "accept": "application/json, text/javascript, */*; q=0.01",
                "accept-language": "en-US,en;q=0.9,el;q=0.8,de;q=0.7",
                "content-type": "application/json",
                "origin": "https://boxnow.gr",
                "referer": "https://boxnow.gr/",
            },
            json={"parcelId": tracking_number},
        )

    def parse(
        self, tracking_number: str, response: requests.Response
    ) -> Package:
        data = self._json(response)
        self._require(isinstance(data, dict))
        parcels = data.get("data", [])
        if not parcels:
            return self.not_found_package()
        self._require(isinstance(parcels, list) and isinstance(parcels[0], dict))

        parcel = parcels[0]
        package = self._found_package()
        package.delivered = parcel.get("state") == "delivered"

        events = parcel.get("events", [])
        self._require(isinstance(events, list))
        for event in events:
            if not isinstance(event, dict):
                continue
            event_type = str(event.get("type", "") or "")
            self._append(
                package,
                parse_iso_datetime(event.get("createTime")),
                event.get("locationDisplayName"),
                _EVENT_TYPES.get(event_type, event_type),
            )
        return package
