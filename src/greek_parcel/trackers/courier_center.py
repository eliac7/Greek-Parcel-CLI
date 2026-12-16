from typing import Optional

import requests

from greek_parcel.core.constants import DELIVERY_INDICATORS
from greek_parcel.core.models import Package, parse_datetime
from greek_parcel.trackers.base import CourierTracker


class CourierCenterTracker(CourierTracker):
    name = "couriercenter"
    display_name = "CourierCenter"
    patterns = (r"^\d{12}$", r"^\d{10,12}$")
    not_found_statuses = (404,)

    def fetch(self, tracking_number: str) -> Optional[requests.Response]:
        return self._get(
            self._url(
                "https://courier.gr/track/result?tracknr={tracking}", tracking_number
            )
        )

    def parse(
        self, tracking_number: str, response: requests.Response
    ) -> Package:
        soup = self._html(response)
        if soup.find("h4", {"class": "error"}):
            return self.not_found_package()

        rows = soup.find_all("div", {"class": "tr"})
        status_div = soup.find("div", {"class": "status"})
        self._require(len(rows) > 1 or status_div is not None)

        package = self._found_package()
        for row in rows[1:]:
            date_div = row.find("div", {"id": "date"})
            time_div = row.find("div", {"id": "time"})
            if not (date_div and time_div):
                continue
            area_div = row.find("div", {"id": "area"})
            action_div = row.find("div", {"id": "action"}) or row.find(
                "div", {"id": "actions"}
            )
            dt = parse_datetime(
                f"{date_div.text.strip()} {time_div.text.strip()}",
                ("%d/%m/%Y %H:%M",),
            )
            self._append(
                package,
                dt,
                area_div.text.strip() if area_div else "",
                action_div.text.strip() if action_div else "",
            )

        indicator = DELIVERY_INDICATORS.get(self.name, "")
        if status_div and indicator and indicator in status_div.text:
            package.delivered = True
        return package
