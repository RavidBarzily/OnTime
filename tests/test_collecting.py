"""Criteria 1, 2 and 4: which stops are asked for, and when."""

import threading
from collections import Counter
from datetime import datetime, timedelta

from tests.fakes import START, Reply, good_reply
from tests.harness import SETTINGS, STOPS, CollectorProject


def round_times(rounds: int) -> list[datetime]:
    return [START + timedelta(minutes=i) for i in range(rounds)]


def test_round_asks_for_every_stop_once(project: CollectorProject) -> None:
    project.run()

    requests = project.source.requests
    address = SETTINGS["base_address"] + "/siri/get_routes_for_stop/"
    assert Counter(request.stop_code for request in requests) == Counter(STOPS)
    assert all(request.url == f"{address}{request.stop_code}" for request in requests)


def test_rounds_start_sixty_seconds_apart(project: CollectorProject) -> None:
    project.run(rounds=5)

    sent_times = Counter(request.sent_at for request in project.source.requests)
    assert sent_times == dict.fromkeys(round_times(5), len(STOPS))


def test_slow_answer_does_not_delay_the_next_round(project: CollectorProject) -> None:
    slow_reply = good_reply(12006)
    slow_reply.delay = 8
    project.source.set_replies(12006, slow_reply)

    project.run(rounds=5)

    slow_requests = [
        request for request in project.source.requests if request.stop_code == 12006
    ]
    assert [request.sent_at for request in slow_requests] == round_times(5)


def test_calls_of_a_round_run_in_parallel(project: CollectorProject) -> None:
    # The barrier opens only when all the calls are in progress together.
    project.source.barrier = threading.Barrier(len(STOPS), timeout=2)

    project.run()

    assert not project.source.barrier.broken
    assert len(project.source.requests) == len(STOPS)


def test_every_call_has_a_ten_second_timeout(project: CollectorProject) -> None:
    project.run()

    assert {request.timeout for request in project.source.requests} == {10}


def test_every_minute_of_an_hour_has_a_round(project: CollectorProject) -> None:
    timeout_reply = Reply(error=TimeoutError("timed out"), delay=10)
    project.source.set_replies(12006, timeout_reply)

    project.run(rounds=60)

    first_calls = [call for call in project.calls() if not call["is_retry"]]
    sent_times = {request.sent_at for request in project.source.requests}
    assert set(round_times(60)) <= sent_times
    assert len(first_calls) == 60 * len(STOPS)


def test_stops_change_with_the_stops_file_and_a_restart(
    project: CollectorProject,
) -> None:
    project.run()
    project.source.requests.clear()
    new_stops = [*STOPS[1:], 5200]
    project.write_stops(new_stops)

    project.run()

    asked_stops = Counter(request.stop_code for request in project.source.requests)
    assert asked_stops == Counter(new_stops)
