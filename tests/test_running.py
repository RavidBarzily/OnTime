"""Criteria 11 to 13: starting without a console, being killed, and running once."""

import sys
from datetime import datetime
from pathlib import Path

import pytest

from tests.fakes import Reply, StopRun, empty_reply
from tests.harness import STOPS, CollectorProject


def test_runs_without_a_console_from_another_folder(
    project: CollectorProject, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other_folder = tmp_path / "other"
    other_folder.mkdir()
    monkeypatch.chdir(other_folder)
    # A program without a console window has no screen output at all.
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)

    project.run()

    assert len(project.calls()) == len(STOPS)
    assert project.log_path.is_file()
    assert list(other_folder.iterdir()) == []


def test_kill_loses_at_most_the_current_round(project: CollectorProject) -> None:
    project.source.set_replies(12006, empty_reply(12006), Reply(error=StopRun()))
    first_round = project.clock.utc_now()

    project.run(rounds=3)

    kept_calls = [
        call
        for call in project.calls()
        if datetime.fromisoformat(call["requested_at"]) == first_round
    ]
    assert len(project.source.requests) <= 2 * len(STOPS)
    assert len(kept_calls) == len(STOPS)
    assert project.query("PRAGMA integrity_check") == [{"integrity_check": "ok"}]


def test_collection_resumes_after_a_kill(project: CollectorProject) -> None:
    project.source.set_replies(12006, Reply(error=StopRun()), empty_reply(12006))
    project.run()
    project.clock.advance(300)
    restart_time = project.clock.utc_now()

    project.run()

    new_calls = [
        call
        for call in project.calls()
        if datetime.fromisoformat(call["requested_at"]) >= restart_time
    ]
    assert len(new_calls) == len(STOPS)
    assert {call["outcome"] for call in new_calls} == {"good"}


def test_second_collector_makes_no_calls_and_exits(
    project: CollectorProject,
) -> None:
    # The second one starts while the first waits for its next round.
    project.clock.on_sleep = project.start_collector

    project.run(rounds=3)

    assert len(project.source.requests) == 3 * len(STOPS)
    assert len(project.calls()) == 3 * len(STOPS)
    assert len(project.log_lines("already running")) == 1
