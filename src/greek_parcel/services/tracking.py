"""Tracking service: courier selection, concurrent lookup and result model."""

import concurrent.futures
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple

from greek_parcel.core.exceptions import (
    CourierNotFoundError,
    TrackingError,
)
from greek_parcel.core.models import Package
from greek_parcel.trackers import (
    HttpClient,
    canonical_courier_name,
    get_tracker,
    list_couriers,
)
from greek_parcel.trackers.registry import identify_courier


class Outcome(Enum):
    FOUND = "found"
    NOT_FOUND = "not_found"
    ERROR = "error"


@dataclass
class CourierResult:
    courier: str
    package: Optional[Package] = None
    error: Optional[TrackingError] = None

    @property
    def found(self) -> bool:
        return self.package is not None and self.package.found


@dataclass
class LookupResult:
    tracking_number: str
    couriers: List[str]
    results: Dict[str, CourierResult] = field(default_factory=dict)
    detected: List[str] = field(default_factory=list)
    single: bool = False

    @property
    def found_courier(self) -> Optional[str]:
        return next(
            (
                name
                for name in self.couriers
                if self.results.get(name) is not None and self.results[name].found
            ),
            None,
        )

    @property
    def package(self) -> Optional[Package]:
        courier = self.found_courier
        return self.results[courier].package if courier else None

    @property
    def errors(self) -> Dict[str, TrackingError]:
        return {
            name: result.error
            for name, result in self.results.items()
            if result.error is not None
        }

    @property
    def all_failed(self) -> bool:
        return bool(self.results) and all(
            result.error is not None for result in self.results.values()
        )

    @property
    def outcome(self) -> Outcome:
        if self.found_courier:
            return Outcome.FOUND
        if self.all_failed:
            return Outcome.ERROR
        return Outcome.NOT_FOUND


def _run_tracker(
    courier: str,
    tracking_number: str,
    http: Optional[HttpClient] = None,
) -> CourierResult:
    try:
        tracker = get_tracker(courier, http=http)
        if tracker is None:
            return CourierResult(
                courier, error=CourierNotFoundError(courier)
            )
        return CourierResult(courier, package=tracker.track(tracking_number))
    except TrackingError as e:
        return CourierResult(courier, error=e)
    except Exception as e:  # Unexpected bug; surface as a non-retryable error.
        return CourierResult(courier, error=TrackingError(str(e)))


def lookup(
    tracking_number: str,
    courier: Optional[str] = None,
    http: Optional[HttpClient] = None,
) -> LookupResult:
    """Track a number with one courier or all matching couriers concurrently."""
    if courier:
        canonical = canonical_courier_name(courier)
        if not canonical:
            raise CourierNotFoundError(courier)
        couriers = [canonical]
        detected: List[str] = []
    else:
        detected = identify_courier(tracking_number)
        couriers = detected or list_couriers()

    result = LookupResult(
        tracking_number=tracking_number,
        couriers=couriers,
        detected=detected,
        single=bool(courier),
    )

    if len(couriers) == 1:
        outcome = _run_tracker(couriers[0], tracking_number, http)
        result.results[outcome.courier] = outcome
        return result

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=max(1, len(couriers))
    ) as executor:
        future_to_courier = {
            executor.submit(_run_tracker, name, tracking_number, http): name
            for name in couriers
        }
        for future in concurrent.futures.as_completed(future_to_courier):
            outcome = future.result()
            result.results[outcome.courier] = outcome
    return result


def refresh_history(
    history_items: List[dict],
    http: Optional[HttpClient] = None,
    max_workers: int = 4,
) -> List[Tuple[dict, Optional[Package], Optional[TrackingError]]]:
    """Refresh each saved history entry, preserving input order."""

    def check(item: dict):
        courier = str(item.get("courier", ""))
        try:
            result = lookup(item["tracking_number"], courier=courier, http=http)
        except TrackingError as e:
            return item, None, e
        courier_result = result.results.get(result.couriers[0])
        if courier_result is None:
            return item, None, TrackingError(f"Courier {courier} not found.")
        return item, courier_result.package, courier_result.error

    if len(history_items) <= 1:
        return [check(item) for item in history_items]

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=max(1, min(max_workers, len(history_items)))
    ) as executor:
        return list(executor.map(check, history_items))
