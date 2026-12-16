import os
from dataclasses import dataclass, field
from pathlib import Path

from greek_parcel.core.constants import DEFAULT_TIMEOUT

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
DEFAULT_HISTORY_FILE = Path.home() / ".greek_parcel_history.json"


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _user_agent() -> str:
    return os.environ.get("GREEK_PARCEL_USER_AGENT", DEFAULT_USER_AGENT)


@dataclass(frozen=True)
class Settings:
    timeout: float = DEFAULT_TIMEOUT
    user_agent: str = field(default_factory=_user_agent)
    history_path: Path = DEFAULT_HISTORY_FILE
    max_retries: int = 2
    backoff_factor: float = 0.5
    min_request_interval: float = 0.0

    @classmethod
    def from_env(cls) -> "Settings":
        history = os.environ.get("GREEK_PARCEL_HISTORY_FILE")
        return cls(
            timeout=_env_float("GREEK_PARCEL_TIMEOUT", DEFAULT_TIMEOUT),
            user_agent=_user_agent(),
            history_path=Path(history) if history else DEFAULT_HISTORY_FILE,
            max_retries=max(0, _env_int("GREEK_PARCEL_RETRIES", 2)),
            backoff_factor=max(0.0, _env_float("GREEK_PARCEL_BACKOFF", 0.5)),
            min_request_interval=max(
                0.0, _env_float("GREEK_PARCEL_MIN_INTERVAL", 0.0)
            ),
        )
