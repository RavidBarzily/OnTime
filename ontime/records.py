"""The two kinds of record that the collector saves."""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Prediction:
    """One arrival. The fields are in the order of the table's columns."""

    trip_ref: str | None
    service_date: str | None
    route_id: int
    line_name: str | None
    operator: str | None
    vehicle_number: str | None
    origin_departure: str | None
    planned_time: str | None
    predicted_time: str | None


@dataclass
class Call:
    """One request to the source. It is good when it has no failure reason."""

    stop_code: int
    requested_at: datetime
    is_retry: bool
    failure_reason: str | None = None
    http_status: int | None = None
    response_time: str | None = None
    raw_text: str | None = None
    predictions: list[Prediction] = field(default_factory=list)
