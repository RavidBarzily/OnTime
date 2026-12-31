"""Criteria 8 to 10 and 14: failed calls are saved and logged with their reason."""

import json
from dataclasses import dataclass
from http.client import IncompleteRead
from urllib.error import URLError

import pytest

from tests.fakes import EXAMPLE_ANSWER, Reply, answer_reply, example_answer
from tests.harness import STOPS, CollectorProject

VALID_BODY = json.dumps(EXAMPLE_ANSWER)
REFUSED = URLError(ConnectionRefusedError("connection refused"))


@dataclass
class FailureCase:
    """A reply that must fail, and how it is saved."""

    reply: Reply
    reason: str
    step: str = "request"


FAILURE_CASES = {
    "timeout_connecting": FailureCase(
        Reply(error=URLError(TimeoutError("timed out"))), "timeout"
    ),
    "timeout_waiting": FailureCase(Reply(error=TimeoutError("timed out")), "timeout"),
    "timeout_reading": FailureCase(
        Reply(read_error=TimeoutError("timed out")), "timeout"
    ),
    "refused": FailureCase(Reply(error=REFUSED), "connection_error"),
    "reset_reading": FailureCase(
        Reply(read_error=ConnectionResetError("reset")), "connection_error"
    ),
    "cut_off_body": FailureCase(
        Reply(read_error=IncompleteRead(b"{")), "connection_error"
    ),
    "http_401": FailureCase(Reply(status=401, body="rejected"), "http_error"),
    "http_429": FailureCase(Reply(status=429, body="too many"), "http_error"),
    "http_500": FailureCase(Reply(status=500, body="broken"), "http_error"),
    "http_500_valid_body": FailureCase(
        Reply(status=500, body=VALID_BODY), "http_error"
    ),
    "html": FailureCase(Reply(body="<html>שגיאה</html>"), "invalid_json", "check"),
    "empty_body": FailureCase(Reply(body=""), "invalid_json", "check"),
    "wrong_format": FailureCase(Reply(body='{"a": 1}'), "format_error", "check"),
}

BAD_VALUES = {
    "predicted_not_a_time": ("expected_arrival_time", "soon"),
    "predicted_without_offset": ("expected_arrival_time", "2026-12-31T17:04:00"),
    "predicted_impossible": ("expected_arrival_time", "2026-12-31T25:04:00+02:00"),
    "predicted_a_number": ("expected_arrival_time", 5),
    "planned_not_a_time": ("aimed_arrival_time", "soon"),
    "planned_without_offset": ("aimed_arrival_time", "2026-12-31T17:04:00"),
    "route_null": ("route", None),
    "route_id_null": ("route", {"id": None, "short_name": "5"}),
    "route_id_absent": ("route", {"short_name": "5"}),
}

BAD_ANSWERS = {
    "wrong_stop_code": example_answer(11009),
    "no_stop_info": {"incoming_routes": []},
    "stop_info_null": {"stop_info": None, "incoming_routes": []},
    "no_stop_code": {"stop_info": {}, "incoming_routes": []},
    "no_arrival_list": {"stop_info": {"code": 12006}},
    "arrival_list_null": {"stop_info": {"code": 12006}, "incoming_routes": None},
    "arrivals_not_a_list": {"stop_info": {"code": 12006}, "incoming_routes": {}},
    "arrival_not_an_object": {"stop_info": {"code": 12006}, "incoming_routes": ["x"]},
    "answer_is_a_list": [],
    "answer_is_null": None,
}


def assert_format_error(project: CollectorProject, reply: Reply) -> None:
    (call,) = project.calls(12006)
    assert (call["outcome"], call["failure_reason"]) == ("failed", "format_error")
    assert call["http_status"] == 200
    assert call["raw_text"] == reply.body
    assert project.predictions(12006) == []


@pytest.mark.parametrize("case", FAILURE_CASES.values(), ids=FAILURE_CASES.keys())
def test_failure_is_saved_with_its_reason(
    project: CollectorProject, case: FailureCase
) -> None:
    project.source.set_replies(12006, case.reply)

    project.run()

    calls = project.calls(12006)
    assert {call["outcome"] for call in calls} == {"failed"}
    assert {call["failure_reason"] for call in calls} == {case.reason}
    assert project.predictions(12006) == []
    if case.reply.error is not None:
        assert {call["http_status"] for call in calls} == {None}
        assert {call["raw_text"] for call in calls} == {None}
    elif case.reply.read_error is None:
        assert {call["http_status"] for call in calls} == {case.reply.status}


@pytest.mark.parametrize("name", ["http_500", "html", "wrong_format"])
def test_raw_text_of_a_failure_is_saved(project: CollectorProject, name: str) -> None:
    reply = FAILURE_CASES[name].reply
    project.source.set_replies(12006, reply)

    project.run()

    assert {call["raw_text"] for call in project.calls(12006)} == {reply.body}


@pytest.mark.parametrize("case", FAILURE_CASES.values(), ids=FAILURE_CASES.keys())
def test_failure_line_names_step_stop_and_reason(
    project: CollectorProject, case: FailureCase
) -> None:
    project.source.set_replies(12006, case.reply)

    project.run()

    failure_lines = project.log_lines(
        f"step={case.step}", "stop=12006", f"reason={case.reason}"
    )
    assert len(failure_lines) == len(project.calls(12006))


@pytest.mark.parametrize("name", BAD_VALUES)
def test_one_malformed_arrival_fails_the_whole_answer(
    project: CollectorProject, name: str
) -> None:
    field_name, bad_value = BAD_VALUES[name]
    answer = example_answer(12006)
    answer["incoming_routes"][2][field_name] = bad_value
    reply = answer_reply(answer)
    project.source.set_replies(12006, reply)

    project.run()

    assert_format_error(project, reply)


@pytest.mark.parametrize("name", BAD_ANSWERS)
def test_answer_with_a_wrong_shape_fails(project: CollectorProject, name: str) -> None:
    reply = answer_reply(BAD_ANSWERS[name])
    project.source.set_replies(12006, reply)

    project.run()

    assert_format_error(project, reply)


@pytest.mark.parametrize("name", ["refused", "http_500", "html", "wrong_format"])
def test_other_stops_are_saved_when_one_fails(
    project: CollectorProject, name: str
) -> None:
    project.source.set_replies(12006, FAILURE_CASES[name].reply)

    project.run()

    good_stops = [
        call["stop_code"] for call in project.calls() if call["outcome"] == "good"
    ]
    assert sorted(good_stops) == sorted(set(STOPS) - {12006})
    for stop_code in good_stops:
        arrivals = EXAMPLE_ANSWER["incoming_routes"]
        assert len(project.predictions(stop_code)) == len(arrivals)
