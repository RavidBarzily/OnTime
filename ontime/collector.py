"""Asks for every stop once a minute and saves each answer and each failure."""

import logging
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import partial

from ontime import clock, settings
from ontime.answer_check import AnswerError, check_answer
from ontime.api_key import KEY_NAME, ApiKey
from ontime.records import Call
from ontime.request_limit import WINDOW, RequestLimit
from ontime.run_log import start_log
from ontime.single_run import AlreadyRunningError, hold_lock
from ontime.source_client import SourceClient
from ontime.storage import Storage

HTTP_TOO_MANY_REQUESTS = 429
LIMIT_CHECK_SECONDS = 0.1

logger = logging.getLogger(__name__)


class Collector:
    """Runs the rounds. Only the main thread waits and uses the database."""

    def __init__(
        self,
        values: settings.Settings,
        stops: list[int],
        client: SourceClient,
        storage: Storage,
    ) -> None:
        self.values = values
        self.stops = stops
        self.client = client
        self.storage = storage
        recent_times = storage.request_times_since(clock.utc_now() - WINDOW)
        self.limit = RequestLimit(values.request_limit, recent_times)

    def run(self) -> None:
        interval = self.values.interval_seconds
        while True:
            while not self.limit.has_room(len(self.stops)):
                clock.sleep(LIMIT_CHECK_SECONDS)

            round_start = clock.utc_now()
            self.run_round()
            elapsed = (clock.utc_now() - round_start).total_seconds()
            # Both limits matter: a round can be late, and a clock can be set back.
            clock.sleep(min(max(interval - elapsed, 0), interval))

    def run_round(self) -> None:
        calls = self.send_calls(self.stops, is_retry=False)
        failed_stops = [call.stop_code for call in calls if can_retry(call)]
        if not failed_stops:
            return

        clock.sleep(self.values.retry_delay_seconds)
        retry_stops = failed_stops[: self.limit.count_retries(len(self.stops))]
        if retry_stops:
            self.send_calls(retry_stops, is_retry=True)

    def send_calls(self, stop_codes: list[int], is_retry: bool) -> list[Call]:
        """Make the calls in parallel, then save them."""
        make_call = partial(self.make_call, is_retry=is_retry)
        with ThreadPoolExecutor(max_workers=len(stop_codes)) as executor:
            calls = list(executor.map(make_call, stop_codes))

        self.limit.add([call.requested_at for call in calls])
        for call in calls:
            self.save_call(call)
        return calls

    def make_call(self, stop_code: int, is_retry: bool) -> Call:
        call = Call(stop_code, clock.utc_now(), is_retry)
        reply = self.client.fetch(stop_code)
        call.http_status = reply.http_status
        if reply.failure_reason is not None:
            mark_failed(call, "request", reply.failure_reason, reply.detail)
        else:
            try:
                answer = check_answer(reply.body, stop_code)
                call.response_time = answer.response_time
                call.predictions = answer.predictions
            except AnswerError as error:
                mark_failed(call, "check", error.reason, str(error))

        if call.failure_reason is not None and reply.body is not None:
            call.raw_text = reply.body.decode("utf-8", errors="replace")
        return call

    def save_call(self, call: Call) -> None:
        try:
            self.storage.save_call(call)
        # The last two come from values that SQLite cannot hold.
        except (sqlite3.Error, UnicodeEncodeError, OverflowError) as error:
            logger.error(
                "step=save stop=%s reason=%s %s",
                call.stop_code,
                type(error).__name__,
                error,
            )


def mark_failed(call: Call, step: str, reason: str, detail: str) -> None:
    call.failure_reason = reason
    logger.error("step=%s stop=%s reason=%s %s", step, call.stop_code, reason, detail)


def can_retry(call: Call) -> bool:
    if call.http_status == HTTP_TOO_MANY_REQUESTS:
        return False
    return call.failure_reason not in (None, "format_error")


def load_round_stops(request_limit: int) -> list[int]:
    stops = settings.load_stops()
    if len(stops) > request_limit:
        raise settings.SettingsError(
            f"stops.toml has {len(stops)} stops, but request_limit is {request_limit}"
        )
    return stops


def collect(values: settings.Settings, api_key: ApiKey) -> None:
    """Prepare everything a round needs, then run rounds until stopped."""
    stops = load_round_stops(values.request_limit)
    api_key.load(settings.PROJECT_ROOT / ".env")
    if api_key.value is None:
        logger.warning("%s is missing or empty. Running without a key.", KEY_NAME)

    client = SourceClient(values.base_address, values.timeout_seconds, api_key.value)
    with closing(Storage(values.database_path, api_key)) as storage:
        logger.info("Collector started with %s stops", len(stops))
        try:
            Collector(values, stops, client, storage).run()
        finally:
            logger.info("Collector stopped")


def main() -> None:
    values = settings.load_settings()
    api_key = ApiKey()
    start_log(values.log_path, api_key)
    try:
        with hold_lock(values.database_path.with_name("collector.lock")):
            collect(values, api_key)
    except AlreadyRunningError:
        logger.warning("step=start reason=another collector is already running")
    except Exception:
        # Without a console, only the log can show an error that nobody expected.
        logger.exception("step=run reason=unexpected_error")
        sys.exit(1)


if __name__ == "__main__":
    main()
