"""Makes one call to the data source and names the failure if there is one."""

from dataclasses import dataclass
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


@dataclass
class Reply:
    """What came back from the source."""

    http_status: int | None = None
    body: bytes | None = None
    failure_reason: str | None = None
    detail: str = ""


class RefuseRedirects(HTTPRedirectHandler):
    """Turns a redirect into an HTTP error, so the key never reaches another host."""

    def redirect_request(self, *_details: object) -> None:
        return None


class SourceClient:
    """Holds what every call shares: address, timeout and key."""

    def __init__(
        self, base_address: str, timeout_seconds: int, api_key: str | None
    ) -> None:
        self.base_address = base_address
        self.timeout_seconds = timeout_seconds
        self.headers = {} if api_key is None else {"X-API-Key": api_key}
        self.opener = build_opener(RefuseRedirects)

    def fetch(self, stop_code: int) -> Reply:
        address = f"{self.base_address}/siri/get_routes_for_stop/{stop_code}"
        request = Request(address, headers=self.headers)
        reply = Reply()
        try:
            with self.opener.open(request, timeout=self.timeout_seconds) as response:
                reply.http_status = response.status
                reply.body = response.read()
        except HTTPError as error:
            reply.http_status = error.code
            reply.body = read_error_body(error)
            reply.failure_reason = "http_error"
            reply.detail = str(error)
        # The HTTP library raises ValueError for a key that cannot be a header.
        except (OSError, HTTPException, ValueError) as error:
            reply.failure_reason = name_failure(error)
            reply.detail = f"{type(error).__name__}: {error}"
        return reply


def read_error_body(error: HTTPError) -> bytes | None:
    """Return the body of an HTTP error, or None when it did not arrive."""
    try:
        with error:
            return error.read()
    except (OSError, HTTPException):
        return None


def name_failure(error: Exception) -> str:
    cause = error.reason if isinstance(error, URLError) else error
    return "timeout" if isinstance(cause, TimeoutError) else "connection_error"
