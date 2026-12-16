from typing import Optional

import requests

from greek_parcel.core.constants import DELIVERY_INDICATORS
from greek_parcel.core.models import (
    UNKNOWN_DATETIME,
    Package,
    parse_datetime,
)
from greek_parcel.trackers.base import CourierTracker


class SpeedexTracker(CourierTracker):
    name = "speedex"
    display_name = "Speedex"
    patterns = (
        r"^SP\d{8,10}$",
        r"^\d{12}$",
        r"^\d{9}[A-Z]{2}$",
        r"^[A-Z]{2,5}\d{6,10}$",
    )
    not_found_statuses = (404,)

    def fetch(self, tracking_number: str) -> Optional[requests.Response]:
        return self._get(
            self._url(
                "https://www.speedex.gr/speedex/NewTrackAndTrace.aspx?number={tracking}",
                tracking_number,
            )
        )

    def parse(
        self, tracking_number: str, response: requests.Response
    ) -> Package:
        soup = self._html(response)
        if soup.find("div", {"class": "alert-warning"}):
            return self.not_found_package()

        cards = soup.find_all("div", {"class": "timeline-card"})
        self._require(bool(cards))

        package = self._found_package()
        for card in cards:
            title = card.find("h4", {"class": "card-title"})
            small = card.find("span", {"class": "font-small-3"})
            location = ""
            dt = UNKNOWN_DATETIME
            if small and small.contents:
                parts = small.text.strip().rsplit(", ", 1)
                if len(parts) == 2:
                    location, date_raw = parts
                    dt = parse_datetime(date_raw, ("%d/%m/%Y στις %H:%M",))
                else:
                    location = parts[0]
            self._append(
                package,
                dt,
                location,
                title.text.strip() if title else "",
            )

        self._mark_delivered_if_latest(
            package, DELIVERY_INDICATORS.get(self.name, "")
        )
        return package
