"""Criteria 15 to 17: the status report.

The fake clock starts at 17:00:00 in the fixed zone that replaces local time.
"""

import importlib
import sqlite3
from contextlib import closing
from datetime import timedelta

import pytest

from tests.fakes import START, Reply, empty_reply
from tests.harness import CollectorProject

RETRIED_FAILURE = Reply(status=503)
SINGLE_FAILURE = Reply(status=429)
GOOD = empty_reply(12006)


def stop_report(
    stop_code: int, last_good: str, failures: int, gaps: list[str]
) -> list[str]:
    return [
        "",
        f"Stop {stop_code}",
        f"  Last good answer: {last_good}",
        f"  Failures in the last 24 hours: {failures}",
        f"  Gaps in the last 24 hours: {len(gaps)}",
        *[f"    {gap}" for gap in gaps],
    ]


def assert_report(project: CollectorProject, *stop_reports: list[str]) -> None:
    expected = [f"Log file: {project.log_path}"]
    for report in stop_reports:
        expected.extend(report)
    assert project.status().rstrip().splitlines() == expected


def test_report_for_two_stops(project: CollectorProject) -> None:
    project.write_stops([12006, 11009])
    # Four failed rounds of a call and its retry, then a good answer.
    project.source.set_replies(12006, GOOD, *[RETRIED_FAILURE] * 8, GOOD)

    project.run(rounds=6)

    gap = "2026-12-31 17:00:00 to 2026-12-31 17:05:00"
    assert_report(
        project,
        stop_report(12006, "2026-12-31 17:05:00", 8, [gap]),
        stop_report(11009, "2026-12-31 17:05:00", 0, []),
    )


def test_exactly_three_minutes_is_not_a_gap(project: CollectorProject) -> None:
    project.write_stops([12006])
    project.source.set_replies(12006, GOOD, *[SINGLE_FAILURE] * 2, GOOD)

    project.run(rounds=4)

    assert_report(project, stop_report(12006, "2026-12-31 17:03:00", 2, []))


def test_open_gap_appears_after_three_minutes(project: CollectorProject) -> None:
    project.write_stops([12006])
    project.run()
    last_good = "2026-12-31 17:00:00"

    project.clock.current = START + timedelta(minutes=3)
    assert_report(project, stop_report(12006, last_good, 0, []))

    project.clock.advance(1)
    open_gap = f"{last_good} to now"
    assert_report(project, stop_report(12006, last_good, 0, [open_gap]))


def test_only_the_last_day_is_counted(project: CollectorProject) -> None:
    project.write_stops([12006])
    project.source.set_replies(12006, GOOD, *[SINGLE_FAILURE] * 4, GOOD)
    project.run(rounds=6)

    project.clock.advance(timedelta(hours=25).total_seconds())

    # The closed gap and its failures are too old. The open one keeps its true start.
    last_good = "2026-12-31 17:05:00"
    assert_report(project, stop_report(12006, last_good, 0, [f"{last_good} to now"]))


def test_stop_without_a_good_answer(project: CollectorProject) -> None:
    project.write_stops([12006])
    project.source.set_replies(12006, SINGLE_FAILURE)

    project.run(rounds=5)

    open_gap = "2026-12-31 17:00:00 to now"
    assert_report(project, stop_report(12006, "none yet", 5, [open_gap]))


def test_stop_that_was_never_called(project: CollectorProject) -> None:
    project.write_stops([12006])
    project.run()
    project.write_stops([12006, 11009])

    assert_report(
        project,
        stop_report(12006, "2026-12-31 17:00:00", 0, []),
        stop_report(11009, "none yet", 0, []),
    )


def test_missing_database(project: CollectorProject) -> None:
    report = project.status()

    expected = [f"Log file: {project.log_path}", "Database: missing"]
    assert report.rstrip().splitlines() == expected
    assert not project.database_path.exists()


@pytest.mark.parametrize(
    "content", [b"", b"not a database " * 100], ids=["empty", "garbage"]
)
def test_unreadable_database(project: CollectorProject, content: bytes) -> None:
    project.database_path.parent.mkdir()
    project.database_path.write_bytes(content)

    report = project.status()

    assert report.splitlines()[0] == f"Log file: {project.log_path}"
    assert "Database: cannot be read" in report
    assert "Stop " not in report
    assert project.database_path.read_bytes() == content


def test_status_only_reads_and_works_during_a_write(
    project: CollectorProject,
) -> None:
    project.run()
    report_before = project.status()
    calls_before = project.calls()

    with closing(sqlite3.connect(project.database_path)) as connection:
        connection.execute("BEGIN EXCLUSIVE")
        report_during = project.status()
        connection.rollback()

    assert "Stop 12006" in report_before
    assert report_during == report_before
    assert project.calls() == calls_before


def test_clock_gives_utc_and_the_computer_zone() -> None:
    clock_module = importlib.import_module("ontime.clock")

    local_time = clock_module.to_local(START)

    assert clock_module.utc_now().utcoffset() == timedelta(0)
    assert local_time == START
    assert local_time.utcoffset() == START.astimezone().utcoffset()
