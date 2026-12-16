"""Geniki Taxydromiki courier tracker implementation."""

from typing import Optional

import requests

from greek_parcel.core.models import Package, parse_datetime
from greek_parcel.trackers.base import CourierTracker


class GenikiTracker(CourierTracker):
    """Tracker for Geniki Taxydromiki courier service."""

    name = "geniki"
    display_name = "Geniki Taxydromiki"
    patterns = (r"^\d{10}$", r"^[A-Z]{2}\d{8,12}$")
    not_found_statuses = (404,)

    def fetch(self, tracking_number: str) -> Optional[requests.Response]:
        return self._get(
            self._url(
                "https://www.taxydromiki.com/track/{tracking}", tracking_number
            )
        )

    def parse(
        self, tracking_number: str, response: requests.Response
    ) -> Package:
        soup = self._html(response)
        if soup.find("div", {"class": "empty-text"}):
            return self.not_found_package()

        checkpoints = soup.find_all("div", {"class": "tracking-checkpoint"})
        self._require(bool(checkpoints))

        package = self._found_package()
        for ckpt in checkpoints:
            def text_of(cls: str) -> str:
                node = ckpt.find("div", {"class": cls})
                return node.text.strip() if node else ""

            full_date = (
                f"{text_of('checkpoint-date')} {text_of('checkpoint-time')}"
            ).strip()
            date_part = (
                full_date.split(",", 1)[-1].strip()
                if "," in full_date
                else full_date
            )
            self._append(
                package,
                parse_datetime(date_part, ("%d/%m/%Y %H:%M",)),
                text_of("checkpoint-location"),
                text_of("checkpoint-status"),
            )
        return package
