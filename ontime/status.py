"""Prints how the collection is going. It only reads the database."""

import logging
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from itertools import pairwise
from pathlib import Path

from ontime import clock, settings, storage

REPORT_PERIOD = timedelta(hours=24)

logger = logging.getLogger(__name__)


def format_time(moment: datetime) -> str:
    return clock.to_local(moment).strftime("%Y-%m-%d %H:%M:%S")


def list_gaps(
    connection: sqlite3.Connection, stop_code: int, now: datetime, max_gap: timedelta
) -> list[str]:
    """Describe each gap that overlaps the report period, with its true start."""
    period_start = now - REPORT_PERIOD
    first_time = storage.last_good_time(connection, stop_code, before=period_start)
    if first_time is None:
        first_time = storage.first_call_time(connection, stop_code)
    if first_time is None:
        return []

    good_times = storage.good_times_since(connection, stop_code, period_start)
    gaps = [
        f"{format_time(start)} to {format_time(end)}"
        for start, end in pairwise([first_time, *good_times])
        if end - start > max_gap
    ]
    last_time = good_times[-1] if good_times else first_time
    if now - last_time > max_gap:
        gaps.append(f"{format_time(last_time)} to now")
    return gaps


def describe_stop(
    connection: sqlite3.Connection, stop_code: int, now: datetime, max_gap: timedelta
) -> list[str]:
    last_good = storage.last_good_time(connection, stop_code, before=now)
    last_good_text = "none yet" if last_good is None else format_time(last_good)
    failures = storage.count_failures_since(connection, stop_code, now - REPORT_PERIOD)
    gaps = list_gaps(connection, stop_code, now, max_gap)
    return [
        "",
        f"Stop {stop_code}",
        f"  Last good answer: {last_good_text}",
        f"  Failures in the last 24 hours: {failures}",
        f"  Gaps in the last 24 hours: {len(gaps)}",
        *[f"    {gap}" for gap in gaps],
    ]


def describe_stops(
    database_path: Path, stops: list[int], max_gap: timedelta
) -> list[str]:
    """Return the lines for all stops, or one line that says what is wrong."""
    if not database_path.exists():
        return ["Database: missing"]

    now = clock.utc_now()
    lines = []
    try:
        with closing(storage.open_for_reading(database_path)) as connection:
            for stop_code in stops:
                lines.extend(describe_stop(connection, stop_code, now, max_gap))
    except sqlite3.Error as error:
        logger.error("step=read_database reason=%s", error)
        return ["Database: cannot be read"]
    return lines


def main() -> None:
    values = settings.load_settings()
    # The path comes first, so that it appears whatever goes wrong later.
    print(f"Log file: {values.log_path}")
    max_gap = timedelta(minutes=values.gap_minutes)
    for line in describe_stops(values.database_path, settings.load_stops(), max_gap):
        print(line)


if __name__ == "__main__":
    main()
