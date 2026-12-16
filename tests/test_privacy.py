import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from greek_parcel.cli.interactions import handle_history_save
from greek_parcel.core.storage import HistoryStore
from greek_parcel.trackers.speedex import SpeedexTracker


class PrivacyTests(unittest.TestCase):
    def test_no_save_never_reads_or_writes_history(self):
        with patch("greek_parcel.cli.interactions.is_in_history") as lookup, patch(
            "greek_parcel.cli.interactions.add_to_history"
        ) as save:
            for json_output in (False, True):
                handle_history_save("123", "speedex", True, True, json_output)
            lookup.assert_not_called()
            save.assert_not_called()

    def test_history_round_trip_and_permissions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            store = HistoryStore(path)
            store.add("123", "speedex")
            self.assertEqual(store.load()[0]["tracking_number"], "123")
            if os.name == "posix":
                os.chmod(path, 0o644)
                store.save(json.loads(path.read_text(encoding="utf-8")))
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_speedex_uses_https(self):
        response = MagicMock(status_code=200, text='<div class="alert-warning"></div>')
        with patch(
            "greek_parcel.trackers.http.requests.Session.request",
            return_value=response,
        ) as request:
            package = SpeedexTracker().track("123")
            self.assertFalse(package.found)
            self.assertTrue(request.call_args.args[1].startswith("https://"))


if __name__ == "__main__":
    unittest.main()
