"""Criteria 3 and 22: retries, and the limit on requests."""

from datetime import datetime, timedelta
from urllib.error import URLError

import pytest

from tests.fakes import START, Reply, good_reply
from tests.harness import SETTINGS, STOPS, CollectorProject

MADE_UP_KEY = "made-up-key-for-tests"
RETRIED = {
    "timeout": Reply(error=TimeoutError("timed out")),
    "connection_error": Reply(error=URLError(ConnectionRefusedError("refused"))),
    "http_error": Reply(status=503, body="busy"),
    "invalid_json": Reply(body="not JSON"),
}
NOT_RETRIED = {
    "http_429": Reply(status=429, body="too many"),
    "format_error": Reply(body="{}"),
}


def sent_times(project: CollectorProject, stop_code: int) -> list[datetime]:
    requests = project.source.requests
    return [request.sent_at for request in requests if request.stop_code == stop_code]


def busiest_minute(times: list[datetime]) -> int:
    """Count the most requests in any 60 seconds, including both ends."""
    most_requests = 0
    for start in set(times):
        end = start + timedelta(seconds=60)
        in_window = sum(start <= moment <= end for moment in times)
        most_requests = max(most_requests, in_window)
    return most_requests


@pytest.mark.parametrize("name", RETRIED)
def test_failed_call_is_retried_after_five_seconds(
    project: CollectorProject, name: str
) -> None:
    project.source.set_replies(12006, RETRIED[name], good_reply(12006))

    project.run()

    assert sent_times(project, 12006) == [START, START + timedelta(seconds=5)]
    outcomes = [(call["is_retry"], call["outcome"]) for call in project.calls(12006)]
    assert outcomes == [(0, "failed"), (1, "good")]


@pytest.mark.parametrize("name", RETRIED)
def test_failed_retry_is_not_retried_again(
    project: CollectorProject, name: str
) -> None:
    project.source.set_replies(12006, RETRIED[name])

    project.run()

    outcomes = [(call["is_retry"], call["outcome"]) for call in project.calls(12006)]
    assert outcomes == [(0, "failed"), (1, "failed")]


@pytest.mark.parametrize("name", NOT_RETRIED)
def test_some_failures_are_not_retried(project: CollectorProject, name: str) -> None:
    project.source.set_replies(12006, NOT_RETRIED[name])

    project.run()

    assert sent_times(project, 12006) == [START]
    assert len(project.calls(12006)) == 1


def test_good_answers_are_not_retried(project: CollectorProject) -> None:
    project.run()

    assert len(project.source.requests) == len(STOPS)


@pytest.mark.parametrize("api_key", [None, MADE_UP_KEY], ids=["no_key", "key"])
def test_requests_stay_within_the_limit(
    project: CollectorProject, api_key: str | None
) -> None:
    if api_key is not None:
        project.write_key(api_key)
    for stop_code in STOPS:
        project.source.set_replies(stop_code, Reply(status=503))

    project.run(rounds=10)

    times = [request.sent_at for request in project.source.requests]
    first_minute = [moment for moment in times if moment < START + timedelta(minutes=1)]
    first_calls = [call for call in project.calls() if not call["is_retry"]]
    assert busiest_minute(times) <= SETTINGS["request_limit"]
    # 12 calls, and the 6 retries that leave room for the next 12 calls.
    assert len(first_minute) == 18
    assert len(first_calls) == 10 * len(STOPS)
