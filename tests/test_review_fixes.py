import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

from greek_parcel.core.exceptions import (
    CourierNotFoundError,
    CourierResponseError,
    NetworkError,
)
from greek_parcel.core.models import Location, Package
from greek_parcel.core.settings import Settings
from greek_parcel.core.storage import HistoryStore
from greek_parcel.core.validation import (
    InvalidTrackingNumberError,
    normalize_tracking_number,
)
from greek_parcel.services.tracking import Outcome, lookup
from greek_parcel.services.watcher import change_message, snapshot_from_package
from greek_parcel.trackers.boxnow import BoxNowTracker
from greek_parcel.trackers.geniki import GenikiTracker
from greek_parcel.trackers.http import HttpClient
from greek_parcel.trackers.registry import identify_courier
from greek_parcel.trackers.speedex import SpeedexTracker

REQUEST_PATH = "greek_parcel.trackers.http.requests.Session.request"


def fake_http(max_retries=0):
    return HttpClient(
        settings=Settings(max_retries=max_retries, backoff_factor=0, timeout=1)
    )


def response(status=200, text="", payload=None):
    resp = MagicMock(status_code=status, text=text, headers={})
    if payload is not None:
        resp.json.return_value = payload
    return resp


class ValidationTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize_tracking_number("  ab-123 "), "AB-123")

    def test_rejects_injection_and_empty(self):
        for bad in ("", "   ", "../x", "123&foo=bar", "A" * 41, "abc def"):
            with self.assertRaises(InvalidTrackingNumberError):
                normalize_tracking_number(bad)

    def test_identification_fullmatch(self):
        self.assertEqual(identify_courier("1234567890"), identify_courier(" 1234567890\n"))
        self.assertIn("acs", identify_courier("1234567890"))
        self.assertIn("elta", identify_courier("RA123456789GR"))
        self.assertNotIn("acs", identify_courier("1234567890X"))
        self.assertEqual(identify_courier("ZPDJEMVWZLK9Q"), ["skroutz"])
        self.assertEqual(identify_courier("PW272550113GR"), ["elta"])
        self.assertEqual(identify_courier("AB12345678901"), ["geniki"])


class StorageHardeningTests(unittest.TestCase):
    def test_corrupt_or_wrong_schema_returns_empty_and_can_recover(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            store = HistoryStore(path)
            for payload in ("{not json", "null", "{}", "[1, 2]", '[{"x": 1}]'):
                path.write_text(payload, encoding="utf-8")
                self.assertEqual(store.load(), [])
            self.assertTrue(store.add("123", "acs"))
            self.assertEqual(len(store.load()), 1)

    def test_malformed_entries_are_filtered(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            path.write_text(
                json.dumps([{"tracking_number": "123"}, {"nope": 1}, "x"]),
                encoding="utf-8",
            )
            store = HistoryStore(path)
            self.assertEqual(len(store.load()), 1)
            self.assertTrue(store.is_in_history("123"))

    def test_save_failure_returns_false(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            store = HistoryStore(path)
            with patch("greek_parcel.core.storage.os.replace", side_effect=OSError("boom")):
                self.assertFalse(store.save([]))
                self.assertFalse(path.exists())

    def test_remove_reports_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HistoryStore(Path(directory) / "history.json")
            self.assertFalse(store.remove("nope"))


class HttpClientTests(unittest.TestCase):
    def test_not_found_status_returns_none(self):
        with patch(REQUEST_PATH, return_value=response(status=404)) as request:
            result = fake_http().get(
                "https://example.test/", courier="test", not_found_statuses=(404,)
            )
            self.assertIsNone(result)
            self.assertEqual(request.call_count, 1)

    def test_retryable_status_retries_then_succeeds(self):
        responses = [response(status=503), response(status=200, payload={"ok": True})]
        with patch(REQUEST_PATH, side_effect=responses) as request:
            result = fake_http(max_retries=1).get(
                "https://example.test/", courier="test"
            )
            self.assertEqual(result.status_code, 200)
            self.assertEqual(request.call_count, 2)

    def test_non_retryable_status_raises_response_error_without_retry(self):
        with patch(REQUEST_PATH, return_value=response(status=403)) as request:
            with self.assertRaises(CourierResponseError) as ctx:
                fake_http(max_retries=2).get("https://example.test/", courier="test")
            self.assertFalse(ctx.exception.retryable)
            self.assertEqual(request.call_count, 1)

    def test_exhausted_retries_raise_network_error(self):
        with patch(REQUEST_PATH, side_effect=requests.ConnectionError("down")):
            with self.assertRaises(NetworkError) as ctx:
                fake_http(max_retries=1).get("https://example.test/", courier="test")
            self.assertTrue(ctx.exception.retryable)


class TrackerParsingTests(unittest.TestCase):
    def test_geniki_parse_is_pure_and_parses_comma_without_space(self):
        html = (
            '<div class="tracking-checkpoint">'
            '<div class="checkpoint-status">Delivered</div>'
            '<div class="checkpoint-date">Today,12/01/2026</div>'
            '<div class="checkpoint-time">10:30</div>'
            "</div>"
        )
        package = GenikiTracker().parse("1234567890", response(text=html))
        self.assertTrue(package.found)
        self.assertEqual(package.locations[0].datetime, datetime(2026, 1, 12, 10, 30))

    def test_geniki_error_page_raises_response_error(self):
        with patch(REQUEST_PATH, return_value=response(status=500, text="oops")):
            with self.assertRaises(NetworkError):
                GenikiTracker(http=fake_http()).track("1234567890")

    def test_geniki_empty_marker_is_not_found(self):
        html = '<div class="empty-text">nothing</div>'
        with patch(REQUEST_PATH, return_value=response(text=html)):
            package = GenikiTracker(http=fake_http()).track("1234567890")
            self.assertFalse(package.found)

    def test_boxnow_mixed_dates_sort_without_error(self):
        data = {
            "data": [
                {
                    "state": "in_transit",
                    "events": [
                        {
                            "createTime": "2025-11-18T13:55:32.015Z",
                            "locationDisplayName": "A",
                            "type": "new",
                        },
                        {
                            "createTime": "not-a-date",
                            "locationDisplayName": "B",
                            "type": "in-depot",
                        },
                    ],
                }
            ]
        }
        package = BoxNowTracker().parse(
            "1234567890", response(payload=data)
        )
        self.assertTrue(package.found)
        self.assertEqual(len(package.locations), 2)
        self.assertTrue(all(loc.datetime.tzinfo is None for loc in package.locations))

    def test_network_error_propagates(self):
        with patch(REQUEST_PATH, side_effect=requests.ConnectionError("down")):
            with self.assertRaises(NetworkError):
                SpeedexTracker(http=fake_http()).track("SP12345678")

    def test_speedex_comma_in_location(self):
        html = (
            '<div class="timeline-card">'
            '<h4 class="card-title">In transit</h4>'
            '<span class="font-small-3">Athens, Center, 01/02/2026 στις 09:15</span>'
            "</div>"
        )
        package = SpeedexTracker().parse("SP12345678", response(text=html))
        self.assertEqual(package.locations[0].location, "Athens, Center")
        self.assertEqual(package.locations[0].datetime, datetime(2026, 2, 1, 9, 15))


class ServiceTests(unittest.TestCase):
    def test_lookup_prefers_candidate_order_and_records_errors(self):
        found_acs = Package(found=True, courier_name="ACS")
        found_acs.locations = [Location(datetime(2026, 1, 1), "a", "d")]

        class FakeTracker:
            def __init__(self, result):
                self.result = result

            def track(self, number):
                if isinstance(self.result, Exception):
                    raise self.result
                return self.result

        trackers = {
            "acs": FakeTracker(CourierResponseError("blocked")),
            "geniki": FakeTracker(Package(found=False, courier_name="Geniki")),
            "boxnow": FakeTracker(found_acs),
        }

        def fake_get_tracker(name, http=None):
            return trackers.get(name)

        with patch(
            "greek_parcel.services.tracking.get_tracker", side_effect=fake_get_tracker
        ), patch(
            "greek_parcel.services.tracking.identify_courier",
            return_value=["acs", "geniki", "boxnow"],
        ):
            result = lookup("1234567890")
        self.assertIs(result.outcome, Outcome.FOUND)
        self.assertEqual(result.found_courier, "boxnow")
        self.assertEqual(result.package, found_acs)
        self.assertIn("acs", result.errors)

    def test_lookup_all_errors_is_error_not_not_found(self):
        class Failing:
            def track(self, number):
                raise NetworkError("down", courier="acs")

        with patch(
            "greek_parcel.services.tracking.get_tracker", return_value=Failing()
        ):
            result = lookup("1234567890", courier="acs")
        self.assertIs(result.outcome, Outcome.ERROR)
        self.assertTrue(result.all_failed)

    def test_lookup_unknown_courier_raises(self):
        with self.assertRaises(CourierNotFoundError):
            lookup("1234567890", courier="does-not-exist")


class WatcherTests(unittest.TestCase):
    def test_snapshot_and_change_detection(self):
        package = Package(found=True)
        package.locations = [Location(datetime(2026, 1, 1), "Athens", "In transit")]
        first = snapshot_from_package(package)
        self.assertIsNone(change_message(first, first))
        package.locations.append(
            Location(datetime(2026, 1, 2), "Athens", "Out for delivery")
        )
        second = snapshot_from_package(package)
        msg = change_message(first, second)
        self.assertIn("Out for delivery", msg)
        self.assertIn("Athens", msg)
        self.assertIsNone(snapshot_from_package(Package(found=False)))


class ModelTests(unittest.TestCase):
    def test_sort_locations(self):
        package = Package(found=True)
        package.locations = [
            Location(datetime(2026, 1, 2), "b", "d2"),
            Location(datetime(2026, 1, 1), "a", "d1"),
        ]
        package.sort_locations()
        self.assertEqual([loc.location for loc in package.locations], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
