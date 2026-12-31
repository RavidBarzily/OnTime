"""The only place that reads the time or waits, so that tests can replace it."""

import time
from datetime import UTC, datetime


def utc_now() -> datetime:
    return datetime.now(UTC)


def sleep(seconds: float) -> None:
    time.sleep(seconds)


def to_local(moment: datetime) -> datetime:
    """Convert a time to the computer's time zone."""
    return moment.astimezone()
