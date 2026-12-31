"""Decides whether an answer is good and extracts its predictions."""

import json
from dataclasses import dataclass
from datetime import datetime

from ontime.records import Prediction


class AnswerError(Exception):
    """The answer is not good. The reason is the one saved with the call."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(detail)
        self.reason = reason


@dataclass
class Answer:
    """The parts of a good answer that are saved."""

    response_time: str | None
    predictions: list[Prediction]


def check_answer(body: bytes, stop_code: int) -> Answer:
    try:
        answer = json.loads(body)
    except (ValueError, RecursionError) as error:
        raise AnswerError("invalid_json", str(error)) from error

    require(isinstance(answer, dict), "the answer is not an object")
    stop_info = answer.get("stop_info")
    require(isinstance(stop_info, dict), "stop_info is missing or not an object")
    require(stop_info.get("code") == stop_code, "stop_info.code is another stop")
    arrivals = answer.get("incoming_routes")
    require(isinstance(arrivals, list), "incoming_routes is missing or not a list")

    return Answer(
        response_time=read_text(answer, "response_time"),
        predictions=[read_arrival(arrival) for arrival in arrivals],
    )


def require(is_valid: bool, detail: str) -> None:
    if not is_valid:
        raise AnswerError("format_error", detail)


def read_arrival(arrival: object) -> Prediction:
    require(isinstance(arrival, dict), "an arrival is not an object")
    route = arrival.get("route")
    require(isinstance(route, dict), "route is missing or not an object")
    # True and False also count as int for isinstance.
    require(type(route.get("id")) is int, "route.id is missing or not an integer")
    agency = route.get("agency")
    require(agency is None or isinstance(agency, dict), "agency is not an object")

    return Prediction(
        trip_ref=read_text(arrival, "dated_vehicle_journey_ref"),
        service_date=read_text(arrival, "data_frame_ref"),
        route_id=route["id"],
        line_name=read_text(route, "short_name") or None,
        operator=read_text(agency or {}, "name"),
        vehicle_number=read_text(arrival, "plate_number"),
        origin_departure=read_text(arrival, "origin_aimed_departure_time"),
        planned_time=read_time(arrival, "aimed_arrival_time"),
        predicted_time=read_time(arrival, "expected_arrival_time"),
    )


def read_text(source: dict, name: str) -> str | None:
    value = source.get(name)
    require(value is None or isinstance(value, str), f"{name} is not text")
    return value


def read_time(source: dict, name: str) -> str | None:
    """Return the time as received, after checking that it has a UTC offset."""
    text = read_text(source, name)
    if text is None:
        return None

    try:
        moment = datetime.fromisoformat(text)
    except ValueError as error:
        raise AnswerError("format_error", f"{name} is not a time") from error
    require(moment.utcoffset() is not None, f"{name} has no UTC offset")
    return text
