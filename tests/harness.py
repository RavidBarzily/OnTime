"""Runs the collector and the status command inside a temporary project."""

import importlib
import logging
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager, suppress
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tests.fakes import LOCAL_ZONE, FakeClock, FakeSource, StopRun

KEY_NAME = "IL_TRANSPORT_API_KEY"
REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
STOPS = [
    12006,
    11009,
    13197,
    13196,
    12017,
    11008,
    11001,
    10030,
    31078,
    33512,
    17038,
    20711,
]
SETTINGS = {
    "base_address": "https://api.ginzburg.io/il_transport",
    "interval_seconds": 60,
    "timeout_seconds": 10,
    "retry_delay_seconds": 5,
    "request_limit": 30,
    "gap_minutes": 3,
    "database_path": "data/ontime.db",
    "log_path": "data/collector.log",
}


def to_fixed_zone(moment: datetime) -> datetime:
    """Stand in for the computer's time zone, so that reports are the same anywhere."""
    return moment.astimezone(LOCAL_ZONE)


def collector_loggers() -> list[logging.Logger]:
    names = [name for name in logging.root.manager.loggerDict if "ontime" in name]
    return [logging.getLogger(), *map(logging.getLogger, names)]


@contextmanager
def separate_logging() -> Iterator[None]:
    """Give each run the empty logging setup that a new process has."""
    root_logger = logging.getLogger()
    root_handlers, root_level = root_logger.handlers, root_logger.level
    root_logger.handlers = []
    try:
        yield
    finally:
        for logger in collector_loggers():
            for handler in logger.handlers:
                handler.close()
            logger.handlers = []
        root_logger.handlers = root_handlers
        root_logger.setLevel(root_level)


class CollectorProject:
    """A temporary project folder with its fake clock and fake source."""

    def __init__(
        self,
        root: Path,
        source: FakeSource,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        self.root = root
        self.source = source
        self.clock: FakeClock = source.clock
        self.monkeypatch = monkeypatch
        self.capsys = capsys
        self.database_path = root / "data" / "ontime.db"
        self.log_path = root / "data" / "collector.log"
        self.write_stops(STOPS)
        lines = [f"{name} = {value!r}" for name, value in SETTINGS.items()]
        self.write_file("settings.toml", "\n".join(lines))

    def write_file(self, name: str, text: str) -> None:
        (self.root / name).write_text(text + "\n", encoding="utf-8")

    def write_stops(self, stop_codes: list[int]) -> None:
        self.write_file("stops.toml", f"stops = {stop_codes}")

    def write_key(self, api_key: str) -> None:
        self.write_file(".env", f"{KEY_NAME}={api_key}")

    def install_fakes(self) -> None:
        clock_module = importlib.import_module("ontime.clock")
        settings_module = importlib.import_module("ontime.settings")
        self.monkeypatch.setattr(clock_module, "utc_now", self.clock.utc_now)
        self.monkeypatch.setattr(clock_module, "sleep", self.clock.sleep)
        self.monkeypatch.setattr(clock_module, "to_local", to_fixed_zone)
        self.monkeypatch.setattr(settings_module, "PROJECT_ROOT", self.root)
        # A key loaded by an earlier run must not reach this one.
        self.monkeypatch.delenv(KEY_NAME, raising=False)

    def run(self, rounds: int = 1) -> None:
        """Run the collector until just before the round after the last one."""
        self.install_fakes()
        length = timedelta(seconds=rounds * SETTINGS["interval_seconds"])
        self.clock.stop_at = self.clock.utc_now() + length
        with separate_logging():
            self.start_collector()

    def start_collector(self) -> None:
        collector_module = importlib.import_module("ontime.collector")
        with suppress(StopRun, SystemExit):
            collector_module.main()

    def status(self) -> str:
        self.install_fakes()
        status_module = importlib.import_module("ontime.status")
        self.capsys.readouterr()
        with separate_logging(), suppress(SystemExit):
            status_module.main()
        return self.capsys.readouterr().out

    def query(self, statement: str) -> list[dict]:
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.row_factory = sqlite3.Row
            return [dict(row) for row in connection.execute(statement)]

    def calls(self, stop_code: int | None = None) -> list[dict]:
        rows = self.query("SELECT * FROM calls ORDER BY id")
        if stop_code is None:
            return rows
        return [row for row in rows if row["stop_code"] == stop_code]

    def predictions(self, stop_code: int) -> list[dict]:
        call_ids = {call["id"] for call in self.calls(stop_code)}
        rows = self.query("SELECT * FROM predictions ORDER BY id")
        return [row for row in rows if row["call_id"] in call_ids]

    def log_lines(self, *parts: str) -> list[str]:
        """Return the log lines that contain every one of the parts."""
        lines = self.log_path.read_text(encoding="utf-8").splitlines()
        return [line for line in lines if all(part in line for part in parts)]
