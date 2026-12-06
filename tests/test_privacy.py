import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from greek_parcel.cli.interactions import handle_history_save
from greek_parcel.core import storage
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
            with patch.object(storage, "HISTORY_FILE", path):
                storage.add_to_history("123", "speedex")
                self.assertEqual(storage.load_history()[0]["tracking_number"], "123")
                if os.name == "posix":
                    os.chmod(path, 0o644)
                    storage.save_history(json.loads(path.read_text(encoding="utf-8")))
                    self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_speedex_uses_https(self):
        with patch("greek_parcel.trackers.speedex.requests.get") as get:
            get.return_value.text = '<div class="alert-warning"></div>'
            SpeedexTracker().track("123")
            self.assertTrue(get.call_args.args[0].startswith("https://"))


if __name__ == "__main__":
    unittest.main()
