"""A fake clock and a fake data source. Nothing here waits or connects."""

import copy
import io
import json
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone
from email.message import Message
from pathlib import Path
from urllib.request import Request

SOURCE_HOST = "api.ginzburg.io"
START = datetime(2026, 12, 31, 15, 0, tzinfo=UTC)
LOCAL_ZONE = timezone(timedelta(hours=2))
MAX_REQUESTS = 5000
EXAMPLE_FILE = Path(__file__).parent / "examples" / "answer.json"
EXAMPLE_ANSWER = json.loads(EXAMPLE_FILE.read_text(encoding="utf-8"))


class StopRun(BaseException):
    """Ends a run like a kill does: `except Exception` does not catch it."""


@dataclass
class Reply:
    """What the fake source does with one request."""

    body: str = ""
    status: int = 200
    error: BaseException | None = None
    read_error: Exception | None = None
    location: str | None = None
    delay: float = 0


@dataclass
class SentRequest:
    """One request that reached the fake source."""

    stop_code: int
    url: str
    host: str
    sent_at: datetime
    timeout: float | None
    api_key: str | None


@dataclass
class FakeClock:
    """Time that moves only when the collector sleeps or a test advances it."""

    current: datetime = START
    stop_at: datetime | None = None
    on_sleep: Callable[[], None] | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)

    def utc_now(self) -> datetime:
        with self.lock:
            return self.current

    def advance(self, seconds: float) -> None:
        with self.lock:
            self.current += timedelta(seconds=seconds)

    def sleep(self, seconds: float) -> None:
        hook, self.on_sleep = self.on_sleep, None
        if hook is not None:
            hook()
        self.advance(max(seconds, 0))

        if self.stop_at is not None and self.utc_now() >= self.stop_at:
            self.current = self.stop_at
            raise StopRun


class FakeResponse(io.BytesIO):
    """The parts of an HTTP response that urllib and its callers use."""

    def __init__(self, reply: Reply, url: str) -> None:
        super().__init__(reply.body.encode("utf-8"))
        self.code = self.status = reply.status
        self.msg = self.reason = "fake reason"
        self.url = url
        self.read_error = reply.read_error
        self.headers = Message()
        self.headers["Content-Type"] = "application/json; charset=utf-8"
        if reply.location is not None:
            self.headers["Location"] = reply.location

    def read(self, size: int | None = -1) -> bytes:
        if self.read_error is not None:
            raise self.read_error
        return super().read(size)

    def info(self) -> Message:
        return self.headers

    def geturl(self) -> str:
        return self.url

    def getcode(self) -> int:
        return self.code


class FakeSource:
    """Answers by stop code and remembers every request."""

    def __init__(self, clock: FakeClock) -> None:
        self.clock = clock
        self.requests: list[SentRequest] = []
        self.replies: dict[int, list[Reply]] = {}
        self.barrier: threading.Barrier | None = None
        self.lock = threading.Lock()

    def set_replies(self, stop_code: int, *replies: Reply) -> None:
        """Give the replies in order. The last one repeats."""
        self.replies[stop_code] = list(replies)

    def open(self, request: Request) -> FakeResponse:
        headers = {name.lower(): value for name, value in request.header_items()}
        reject_line_breaks(headers)
        stop_code = int(request.selector.split("?")[0].rsplit("/", 1)[-1])
        sent_request = SentRequest(
            stop_code=stop_code,
            url=request.full_url,
            host=request.host,
            sent_at=self.clock.utc_now(),
            timeout=request.timeout,
            api_key=headers.get("x-api-key"),
        )
        reply = self.record(sent_request)

        if self.barrier is not None:
            self.barrier.wait()
        self.clock.advance(reply.delay)
        if reply.error is not None:
            raise reply.error
        return FakeResponse(reply, request.full_url)

    def record(self, sent_request: SentRequest) -> Reply:
        with self.lock:
            self.requests.append(sent_request)
            # Without this, a collector that never sleeps would hang the tests.
            if len(self.requests) > MAX_REQUESTS:
                raise StopRun
            return self.next_reply(sent_request)

    def next_reply(self, sent_request: SentRequest) -> Reply:
        if sent_request.host != SOURCE_HOST:
            return Reply(status=500)
        replies = self.replies.get(sent_request.stop_code)
        if replies is None:
            return good_reply(sent_request.stop_code)
        return replies.pop(0) if len(replies) > 1 else replies[0]


def reject_line_breaks(headers: dict[str, str]) -> None:
    """Fail like http.client, which quotes the value in its message."""
    for value in headers.values():
        if "\n" in value:
            raise ValueError(f"Invalid header value {value.encode()!r}")


def example_answer(stop_code: int) -> dict:
    answer = copy.deepcopy(EXAMPLE_ANSWER)
    answer["stop_info"]["code"] = stop_code
    return answer


def answer_reply(answer: object) -> Reply:
    return Reply(body=json.dumps(answer, ensure_ascii=False))


def good_reply(stop_code: int) -> Reply:
    return answer_reply(example_answer(stop_code))


def empty_reply(stop_code: int) -> Reply:
    return answer_reply(example_answer(stop_code) | {"incoming_routes": []})
