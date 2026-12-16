import logging
import re
import time
from typing import Optional

import requests

from greek_parcel.core.exceptions import NetworkError
from greek_parcel.core.models import Package, parse_iso_datetime
from greek_parcel.trackers.base import CourierTracker
from greek_parcel.trackers.http import HttpClient

logger = logging.getLogger(__name__)

_TOKEN_TTL_SECONDS = 600


class ACSTracker(CourierTracker):
    name = "acs"
    display_name = "ACS"
    patterns = (r"^\d{10}$",)

    def __init__(self, http: Optional[HttpClient] = None):
        super().__init__(http)
        self._token: Optional[str] = None
        self._token_expiry: float = 0.0

    def _get_encrypted_key(self) -> Optional[str]:
        """Fetch (and cache) the public token from the ACS website."""
        if self._token and self._token_expiry > time.monotonic():
            return self._token

        urls = (
            "https://www.acscourier.net/el/myacs/anafores-apostolwn/anazitisi-apostolwn/",
            "https://www.acscourier.net/track",
            "https://www.acscourier.net/",
        )

        for page_url in urls:
            try:
                response = self.http.request(
                    "GET",
                    page_url,
                    courier=self.name,
                    label=self.display_name,
                    headers={
                        "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                        "accept-language": "el",
                        "referer": "https://www.acscourier.net/",
                    },
                    check_status=False,
                    max_retries=0,
                )
            except NetworkError as e:
                logger.debug("Error fetching %s: %s", page_url, e)
                continue
            if response is None or response.status_code != 200:
                continue

            html_content = response.text
            app_root = self._html(response).find("div", {"id": "app-root"})
            token = app_root.get("publictoken") if app_root else None
            if not token:
                pattern = r'publicToken=["\']([A-Za-z0-9_-]{100,})["\']'
                match = re.search(pattern, html_content, re.IGNORECASE)
                token = match.group(1) if match else None
            if token and len(token) > 50:
                logger.debug("Found publicToken from %s", page_url)
                self._token = token
                self._token_expiry = time.monotonic() + _TOKEN_TTL_SECONDS
                return token

        logger.warning("Could not find encrypted key on ACS website")
        return None

    def fetch(self, tracking_number: str) -> Optional[requests.Response]:
        encrypted_key = self._get_encrypted_key()
        if not encrypted_key:
            raise NetworkError(
                "Could not fetch encrypted key from ACS website", courier=self.name
            )
        return self._get(
            self._url(
                "https://api.acscourier.net/api/parcels/search/{tracking}",
                tracking_number,
            ),
            headers={
                "accept": "application/json",
                "accept-language": "el",
                "authorization": "Bearer null",
                "dnt": "1",
                "origin": "https://www.acscourier.net",
                "referer": "https://www.acscourier.net/",
                "sec-ch-ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
                "sec-ch-ua-mobile": "?0",
                "sec-ch-ua-platform": '"Windows"',
                "sec-fetch-dest": "empty",
                "sec-fetch-mode": "cors",
                "sec-fetch-site": "same-site",
                "x-country": "GR",
                "x-encrypted-key": encrypted_key,
                "x-subscription-id": "",
            },
        )

    def parse(
        self, tracking_number: str, response: requests.Response
    ) -> Package:
        data = self._json(response)
        self._require(isinstance(data, dict))
        items = data.get("items")
        if not items:
            return self.not_found_package()

        item = items[0]
        self._require(isinstance(item, dict))
        if item.get("notes") == "Η αποστολή δεν βρέθηκε":
            return self.not_found_package()

        package = self._found_package()
        package.delivered = bool(item.get("isDelivered", False))

        for point in item.get("statusHistory") or []:
            if not isinstance(point, dict):
                continue
            self._append(
                package,
                parse_iso_datetime(point.get("controlPointDate")),
                point.get("controlPoint"),
                point.get("description"),
            )
        return package
