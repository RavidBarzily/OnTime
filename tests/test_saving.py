"""Criteria 5 to 7: what a call and a good answer leave in the database."""

import sqlite3
from collections import Counter
from contextlib import closing, suppress
from datetime import datetime, timedelta

import pytest

from tests.fakes import (
    EXAMPLE_ANSWER,
    Reply,
    answer_reply,
    empty_reply,
    example_answer,
)
from tests.harness import STOPS, CollectorProject

SOURCE_FIELDS = {
    "trip_ref": ["dated_vehicle_journey_ref"],
    "service_date": ["data_frame_ref"],
    "route_id": ["route", "id"],
    "line_name": ["route", "short_name"],
    "operator": ["route", "agency", "name"],
    "vehicle_number": ["plate_number"],
    "origin_departure": ["origin_aimed_departure_time"],
    "planned_time": ["aimed_arrival_time"],
    "predicted_time": ["expected_arrival_time"],
}
OPTIONAL_COLUMNS = [column for column in SOURCE_FIELDS if column != "route_id"]


def source_value(arrival: dict, column: str) -> object:
    value = arrival
    for name in SOURCE_FIELDS[column]:
        value = value[name]
    return value


def remove_value(arrival: dict, column: str, is_absent: bool) -> None:
    *parents, last_name = SOURCE_FIELDS[column]
    for name in parents:
        arrival = arrival[name]
    if is_absent:
        del arrival[last_name]
    else:
        arrival[last_name] = None


def test_every_call_and_retry_has_one_record(project: CollectorProject) -> None:
    project.source.set_replies(12006, Reply(status=500), empty_reply(12006))

    project.run(rounds=2)

    calls = project.calls()
    saved = Counter(
        (call["stop_code"], datetime.fromisoformat(call["requested_at"]))
        for call in calls
    )
    sent = Counter(
        (request.stop_code, request.sent_at) for request in project.source.requests
    )
    assert saved == sent
    assert len(calls) == 2 * len(STOPS) + 1
    outcomes = [(call["is_retry"], call["outcome"]) for call in project.calls(12006)]
    assert outcomes == [(0, "failed"), (1, "good"), (0, "good")]


def test_our_times_are_saved_in_utc(project: CollectorProject) -> None:
    project.run()

    saved_times = [
        datetime.fromisoformat(call["requested_at"]) for call in project.calls()
    ]
    assert {moment.utcoffset() for moment in saved_times} == {timedelta(0)}


def test_good_answer_is_saved_as_received(project: CollectorProject) -> None:
    project.run()

    (call,) = project.calls(12006)
    assert (call["outcome"], call["failure_reason"]) == ("good", None)
    assert (call["http_status"], call["raw_text"]) == (200, None)
    assert call["response_time"] == EXAMPLE_ANSWER["response_time"]

    predictions = project.predictions(12006)
    arrivals = EXAMPLE_ANSWER["incoming_routes"]
    assert len(predictions) == len(arrivals)
    for column in SOURCE_FIELDS:
        saved = [prediction[column] for prediction in predictions]
        # An empty line name counts as missing.
        expected = [source_value(arrival, column) or None for arrival in arrivals]
        assert Counter(saved) == Counter(expected), column


def test_empty_list_is_good_without_predictions(project: CollectorProject) -> None:
    project.source.set_replies(12006, empty_reply(12006))

    project.run()

    (call,) = project.calls(12006)
    assert (call["outcome"], call["failure_reason"]) == ("good", None)
    assert project.predictions(12006) == []


@pytest.mark.parametrize("is_absent", [False, True], ids=["null", "absent"])
@pytest.mark.parametrize("column", OPTIONAL_COLUMNS)
def test_missing_value_is_saved_as_missing(
    project: CollectorProject, column: str, is_absent: bool
) -> None:
    answer = example_answer(12006)
    # This arrival has every value, including a planned time.
    arrival = answer["incoming_routes"][1]
    remove_value(arrival, column, is_absent)
    answer["incoming_routes"] = [arrival]
    project.source.set_replies(12006, answer_reply(answer))

    project.run()

    (call,) = project.calls(12006)
    (prediction,) = project.predictions(12006)
    missing_columns = [name for name, value in prediction.items() if value is None]
    assert call["outcome"] == "good"
    assert missing_columns == [column]


@pytest.mark.parametrize("is_absent", [False, True], ids=["null", "absent"])
def test_missing_response_time_is_saved_as_missing(
    project: CollectorProject, is_absent: bool
) -> None:
    answer = example_answer(12006)
    answer["response_time"] = None
    if is_absent:
        del answer["response_time"]
    project.source.set_replies(12006, answer_reply(answer))

    project.run()

    (call,) = project.calls(12006)
    assert (call["outcome"], call["response_time"]) == ("good", None)
    assert len(project.predictions(12006)) == len(answer["incoming_routes"])


def test_unchanged_predictions_are_saved_every_round(
    project: CollectorProject,
) -> None:
    project.run(rounds=3)

    arrivals = EXAMPLE_ANSWER["incoming_routes"]
    assert len(project.predictions(12006)) == 3 * len(arrivals)


def test_call_and_its_predictions_are_saved_together(
    project: CollectorProject,
) -> None:
    project.source.set_replies(12006, empty_reply(12006))
    project.run()
    last_trip = EXAMPLE_ANSWER["incoming_routes"][-1]["dated_vehicle_journey_ref"]
    with closing(sqlite3.connect(project.database_path)) as connection:
        connection.execute(
            "CREATE TRIGGER refuse_last BEFORE INSERT ON predictions "
            f"WHEN NEW.trip_ref = '{last_trip}' "
            "BEGIN SELECT RAISE(ABORT, 'refused by the test'); END"
        )
    project.source.set_replies(12006, answer_reply(example_answer(12006)))

    # SPEC.md does not say whether a database error ends the run.
    with suppress(sqlite3.Error):
        project.run()

    # Only the first run's empty answer is left: the second was refused as a whole.
    good_calls = [call for call in project.calls(12006) if call["outcome"] == "good"]
    orphans = project.query(
        "SELECT * FROM predictions WHERE call_id NOT IN (SELECT id FROM calls)"
    )
    assert len(good_calls) == 1
    assert project.predictions(12006) == []
    assert orphans == []
