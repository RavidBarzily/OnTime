"""Creates the tables, saves calls with their predictions, answers status queries."""

import sqlite3
from dataclasses import astuple
from datetime import datetime
from pathlib import Path

from ontime.api_key import ApiKey
from ontime.records import Call

# Short, so that a locked database cannot use up a whole round.
LOCK_WAIT_SECONDS = 2
TABLES = """
CREATE TABLE IF NOT EXISTS calls (
    id INTEGER PRIMARY KEY,
    stop_code INTEGER NOT NULL,
    requested_at TEXT NOT NULL,
    is_retry INTEGER NOT NULL,
    outcome TEXT NOT NULL,
    failure_reason TEXT,
    http_status INTEGER,
    response_time TEXT,
    raw_text TEXT
);
CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY,
    call_id INTEGER NOT NULL REFERENCES calls (id),
    trip_ref TEXT,
    service_date TEXT,
    route_id INTEGER NOT NULL,
    line_name TEXT,
    operator TEXT,
    vehicle_number TEXT,
    origin_departure TEXT,
    planned_time TEXT,
    predicted_time TEXT
);
CREATE INDEX IF NOT EXISTS calls_by_stop ON calls (stop_code, requested_at);
"""
INSERT_CALL = """
INSERT INTO calls (stop_code, requested_at, is_retry, outcome, failure_reason,
    http_status, response_time, raw_text)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
"""
INSERT_PREDICTION = """
INSERT INTO predictions (call_id, trip_ref, service_date, route_id, line_name,
    operator, vehicle_number, origin_departure, planned_time, predicted_time)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


def to_saved_time(moment: datetime) -> str:
    # A fixed width keeps the order of the texts equal to the order of the times.
    return moment.isoformat(timespec="microseconds")


class Storage:
    """The collector's connection, which never writes the API key."""

    def __init__(self, database_path: Path, api_key: ApiKey) -> None:
        database_path.parent.mkdir(parents=True, exist_ok=True)
        self.api_key = api_key
        self.connection = sqlite3.connect(database_path, timeout=LOCK_WAIT_SECONDS)
        # This mode lets the status command read while the collector writes.
        self.connection.execute("PRAGMA journal_mode = WAL")
        self.connection.executescript(TABLES)

    def close(self) -> None:
        self.connection.close()

    def save_call(self, call: Call) -> None:
        """Save a call and its predictions together, or neither."""
        call_values = (
            call.stop_code,
            to_saved_time(call.requested_at),
            call.is_retry,
            "good" if call.failure_reason is None else "failed",
            call.failure_reason,
            call.http_status,
            call.response_time,
            call.raw_text,
        )
        with self.connection:
            cursor = self.connection.execute(INSERT_CALL, self.clean_row(call_values))
            rows = [
                (cursor.lastrowid, *self.clean_row(astuple(prediction)))
                for prediction in call.predictions
            ]
            self.connection.executemany(INSERT_PREDICTION, rows)

    def clean_row(self, values: tuple) -> tuple:
        return tuple(
            self.api_key.clean(value) if isinstance(value, str) else value
            for value in values
        )

    def request_times_since(self, start: datetime) -> list[datetime]:
        rows = self.connection.execute(
            "SELECT requested_at FROM calls WHERE requested_at >= ?",
            (to_saved_time(start),),
        )
        return [datetime.fromisoformat(row[0]) for row in rows]


def open_for_reading(database_path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{database_path.as_uri()}?mode=ro", uri=True)


def last_good_time(
    connection: sqlite3.Connection, stop_code: int, before: datetime
) -> datetime | None:
    row = connection.execute(
        "SELECT MAX(requested_at) FROM calls "
        "WHERE stop_code = ? AND outcome = 'good' AND requested_at < ?",
        (stop_code, to_saved_time(before)),
    ).fetchone()
    return None if row[0] is None else datetime.fromisoformat(row[0])


def first_call_time(connection: sqlite3.Connection, stop_code: int) -> datetime | None:
    row = connection.execute(
        "SELECT MIN(requested_at) FROM calls WHERE stop_code = ?", (stop_code,)
    ).fetchone()
    return None if row[0] is None else datetime.fromisoformat(row[0])


def good_times_since(
    connection: sqlite3.Connection, stop_code: int, start: datetime
) -> list[datetime]:
    rows = connection.execute(
        "SELECT requested_at FROM calls WHERE stop_code = ? AND outcome = 'good' "
        "AND requested_at >= ? ORDER BY requested_at",
        (stop_code, to_saved_time(start)),
    )
    return [datetime.fromisoformat(row[0]) for row in rows]


def count_failures_since(
    connection: sqlite3.Connection, stop_code: int, start: datetime
) -> int:
    row = connection.execute(
        "SELECT COUNT(*) FROM calls "
        "WHERE stop_code = ? AND outcome = 'failed' AND requested_at >= ?",
        (stop_code, to_saved_time(start)),
    ).fetchone()
    return row[0]
