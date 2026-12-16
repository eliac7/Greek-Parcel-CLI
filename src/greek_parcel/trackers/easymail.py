from typing import Optional

import requests

from greek_parcel.core.constants import DELIVERY_INDICATORS
from greek_parcel.core.models import (
    UNKNOWN_DATETIME,
    Package,
    parse_datetime,
)
from greek_parcel.trackers.base import CourierTracker


class EasyMailTracker(CourierTracker):
    name = "easymail"
    display_name = "EasyMail"
    patterns = (r"^EM\d{9}[A-Z]{2}$", r"^\d{11}$", r"^\d{10,12}$")
    not_found_statuses = (404,)

    def fetch(self, tracking_number: str) -> Optional[requests.Response]:
        return self._get(
            self._url(
                "https://trackntrace.easymail.gr/{tracking}", tracking_number
            )
        )

    def parse(
        self, tracking_number: str, response: requests.Response
    ) -> Package:
        soup = self._html(response)
        if soup.find("div", {"class": "cus-alert"}):
            return self.not_found_package()

        tbodies = soup.find_all("tbody")
        self._require(len(tbodies) >= 2)

        package = self._found_package()
        for row in tbodies[1].find_all("tr"):
            cols = row.find_all("td")
            if len(cols) < 3:
                continue
            raw_date = cols[0].text.strip()
            dt = parse_datetime(raw_date, ("%d/%m/%Y %H:%M:%S",))
            if dt is UNKNOWN_DATETIME:
                # Retry ignoring any fractional-seconds suffix.
                dt = parse_datetime(raw_date[:19], ("%d/%m/%Y %H:%M:%S",))
            self._append(package, dt, cols[2].text.strip(), cols[1].text.strip())

        self._mark_delivered_if_latest(
            package, DELIVERY_INDICATORS.get(self.name, "")
        )
        return package
