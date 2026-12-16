import threading
import time
from typing import Any, Dict, Optional, Sequence

import requests

from greek_parcel.core.exceptions import CourierResponseError, NetworkError
from greek_parcel.core.settings import Settings

RETRYABLE_STATUSES = frozenset({408, 425, 429, 500, 502, 503, 504})


class HttpClient:
    """Shared HTTP transport with retries, backoff, throttling and status policy.

    All trackers go through this class so network concerns stay in one place:
    timeouts, User-Agent, retry/backoff on transient failures, per-courier
    throttling, and translating HTTP responses into tracker outcomes.
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        session: Optional[requests.Session] = None,
    ):
        self.settings = settings or Settings.from_env()
        self.session = session or requests.Session()
        self._last_request: Dict[str, float] = {}
        self._throttle_lock = threading.Lock()

    def _throttle(self, courier: str) -> None:
        interval = self.settings.min_request_interval
        if interval <= 0:
            return
        with self._throttle_lock:
            now = time.monotonic()
            last = self._last_request.get(courier)
            if last is not None and now - last < interval:
                time.sleep(interval - (now - last))
            self._last_request[courier] = time.monotonic()

    @staticmethod
    def _retry_after(response: requests.Response) -> Optional[float]:
        value = response.headers.get("Retry-After") if response.headers else None
        if not value:
            return None
        try:
            return max(0.0, float(value))
        except (TypeError, ValueError):
            return None

    def request(
        self,
        method: str,
        url: str,
        *,
        courier: str,
        label: Optional[str] = None,
        headers: Optional[Dict[str, str]] = None,
        check_status: bool = True,
        not_found_statuses: Sequence[int] = (400, 404),
        max_retries: Optional[int] = None,
        **kwargs: Any,
    ) -> Optional[requests.Response]:
        """Perform a request.

        Returns the response, or None when the status is in
        ``not_found_statuses``. Raises NetworkError for transport failures and
        retryable HTTP errors, CourierResponseError for unexpected responses.
        """
        label = label or courier
        merged_headers = {"User-Agent": self.settings.user_agent}
        if headers:
            merged_headers.update(headers)

        retries = self.settings.max_retries if max_retries is None else max_retries
        attempts = max(1, retries + 1)
        last_error: Optional[Exception] = None

        for attempt in range(attempts):
            self._throttle(courier)
            try:
                response = self.session.request(
                    method,
                    url,
                    headers=merged_headers,
                    timeout=self.settings.timeout,
                    **kwargs,
                )
            except requests.RequestException as e:
                last_error = e
                if attempt + 1 < attempts:
                    time.sleep(self.settings.backoff_factor * (2**attempt))
                    continue
                raise NetworkError(
                    f"{label} request failed: {e}", e, courier=courier
                ) from e

            if not check_status:
                return response
            if response.status_code in not_found_statuses:
                return None
            if response.status_code < 400:
                return response

            retryable = response.status_code in RETRYABLE_STATUSES
            if retryable and attempt + 1 < attempts:
                delay = self._retry_after(response)
                if delay is None:
                    delay = self.settings.backoff_factor * (2**attempt)
                time.sleep(delay)
                continue

            message = f"{label} returned HTTP {response.status_code}"
            if retryable:
                raise NetworkError(message, courier=courier)
            raise CourierResponseError(message, courier=courier)

        raise NetworkError(
            f"{label} request failed: {last_error}", last_error, courier=courier
        )

    def get(self, url: str, **kwargs: Any) -> Optional[requests.Response]:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> Optional[requests.Response]:
        return self.request("POST", url, **kwargs)
