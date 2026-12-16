import json
import os
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Union

from greek_parcel.core.logging_config import get_logger
from greek_parcel.core.settings import Settings

logger = get_logger(__name__)
_LOCK_TIMEOUT = 2.0


def _is_valid_entry(item: object) -> bool:
    return isinstance(item, dict) and isinstance(item.get("tracking_number"), str)


class HistoryStore:
    """Local JSON history storage with atomic writes and best-effort locking."""

    def __init__(self, path: Optional[Union[str, Path]] = None):
        self.path = Path(path) if path is not None else Settings.from_env().history_path

    @contextmanager
    def _lock(self) -> Iterator[None]:
        lock_file = self.path.with_name(self.path.name + ".lock")
        deadline = time.monotonic() + _LOCK_TIMEOUT
        fd = None
        while True:
            try:
                fd = os.open(lock_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                break
            except FileExistsError:
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.05)
            except OSError:
                break
        try:
            yield
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                    os.unlink(lock_file)
                except OSError:
                    pass

    def load(self) -> List[Dict]:
        if not self.path.exists():
            return []
        try:
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(self.path, flags)
            with os.fdopen(fd, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError, ValueError):
            return []
        if not isinstance(data, list):
            return []
        return [item for item in data if _is_valid_entry(item)]

    def save(self, history: List[Dict]) -> bool:
        tmp_path = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix=self.path.name + ".", suffix=".tmp", dir=str(self.path.parent)
            )
            tmp_path = Path(tmp_name)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                if os.name == "posix":
                    os.fchmod(f.fileno(), 0o600)
                json.dump(history, f, indent=4, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, self.path)
            if os.name == "posix":
                try:
                    os.chmod(self.path, 0o600)
                except OSError:
                    pass
            return True
        except (OSError, TypeError, ValueError) as e:
            logger.warning("Could not save tracking history: %s", e)
            if tmp_path is not None:
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            return False

    def is_in_history(self, tracking_number: str) -> bool:
        return any(item["tracking_number"] == tracking_number for item in self.load())

    def add(
        self, tracking_number: str, courier: str, alias: Optional[str] = None
    ) -> bool:
        with self._lock():
            history = self.load()
            for item in history:
                if item["tracking_number"] == tracking_number:
                    if alias is not None:
                        item["alias"] = alias
                    item["courier"] = courier
                    return self.save(history)
            history.append(
                {
                    "tracking_number": tracking_number,
                    "courier": courier,
                    "alias": alias or "",
                }
            )
            return self.save(history)

    def remove(self, tracking_number: str) -> bool:
        with self._lock():
            history = self.load()
            new_history = [
                item
                for item in history
                if item["tracking_number"] != tracking_number
            ]
            if len(new_history) == len(history):
                return False
            return self.save(new_history)

    def update_alias(self, tracking_number: str, alias: str) -> bool:
        with self._lock():
            history = self.load()
            for item in history:
                if item["tracking_number"] == tracking_number:
                    item["alias"] = alias
                    self.save(history)
                    return True
            return False
