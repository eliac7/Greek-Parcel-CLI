import re
from datetime import datetime
from typing import Optional

import requests

from greek_parcel.core.constants import DELIVERY_INDICATORS
from greek_parcel.core.models import (
    UNKNOWN_DATETIME,
    Package,
    parse_datetime,
)
from greek_parcel.trackers.base import CourierTracker

_TIME_HH_MM = re.compile(r"^\s*(\d{1,2})\s*:\s*(\d{1,2})\s*$")
_TIME_HH_COLON = re.compile(r"^\s*(\d{1,2})\s*:\s*$")


def _parse_elta_datetime(date_part: str, time_part: str) -> datetime:
    day = parse_datetime(date_part, ("%d-%m-%Y",))
    if day is UNKNOWN_DATETIME:
        return UNKNOWN_DATETIME
    t = str(time_part or "").strip()
    m = _TIME_HH_MM.match(t)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return day.replace(hour=hh, minute=mm)
    m = _TIME_HH_COLON.match(t)
    if m and 0 <= int(m.group(1)) <= 23:
        return day.replace(hour=int(m.group(1)))
    return day


class EltaTracker(CourierTracker):
    name = "elta"
    display_name = "ELTA"
    patterns = (r"^[A-Z]{2}\d{9}[A-Z]{2}$", r"^\d{12}$")
    not_found_statuses = (404,)

    def fetch(self, tracking_number: str) -> Optional[requests.Response]:
        return self._post(
            "https://www.elta-courier.gr/track.php",
            headers={
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            },
            data={"number": tracking_number},
        )

    def parse(
        self, tracking_number: str, response: requests.Response
    ) -> Package:
        response.encoding = "utf-8-sig"
        data = self._json(response)
        self._require(isinstance(data, dict))
        result = data.get("result") or {}
        self._require(isinstance(result, dict))
        if tracking_number not in result:
            return self.not_found_package()

        package_data = result[tracking_number]
        self._require(isinstance(package_data, dict))
        if package_data.get("status") == 0:
            return self.not_found_package()

        package = self._found_package()
        history = package_data.get("result") or []
        self._require(isinstance(history, list))
        for item in history:
            if not isinstance(item, dict):
                continue
            self._append(
                package,
                _parse_elta_datetime(
                    str(item.get("date", "") or ""),
                    str(item.get("time", "") or ""),
                ),
                item.get("place"),
                item.get("status"),
            )

        self._mark_delivered_if_latest(
            package, DELIVERY_INDICATORS.get(self.name, "")
        )
        return package
