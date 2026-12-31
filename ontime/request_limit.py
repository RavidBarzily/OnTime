"""Keeps the number of requests in any 60 seconds within the limit."""

from datetime import datetime, timedelta

from ontime import clock

WINDOW = timedelta(seconds=60)


class RequestLimit:
    """Remembers when the last requests were sent."""

    def __init__(self, max_requests: int, sent_times: list[datetime]) -> None:
        self.max_requests = max_requests
        self.sent_times = sent_times

    def add(self, sent_times: list[datetime]) -> None:
        self.sent_times.extend(sent_times)

    def has_room(self, num_stops: int) -> bool:
        """Say whether a round fits now, counting both ends of the 60 seconds."""
        now = clock.utc_now()
        # Times after now appear when the computer's clock is set back.
        self.sent_times = [
            sent_time
            for sent_time in self.sent_times
            if now - WINDOW <= sent_time <= now
        ]
        return len(self.sent_times) + num_stops <= self.max_requests

    def count_retries(self, num_stops: int) -> int:
        """Return how many retries still leave room for the next round."""
        window_start = clock.utc_now() - WINDOW
        num_recent = sum(sent_time > window_start for sent_time in self.sent_times)
        return max(self.max_requests - num_recent - num_stops, 0)
