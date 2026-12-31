"""Sends the log to a file, because Task Scheduler shows no console."""

import logging
from pathlib import Path

from ontime.api_key import ApiKey

LINE_FORMAT = "%(asctime)s %(levelname)s %(message)s"
TIME_FORMAT = "%Y-%m-%d %H:%M:%S%z"


class CleanFormatter(logging.Formatter):
    """Removes the API key from the finished text, tracebacks included."""

    def __init__(self, api_key: ApiKey) -> None:
        super().__init__(LINE_FORMAT, TIME_FORMAT)
        self.api_key = api_key

    def format(self, record: logging.LogRecord) -> str:
        return self.api_key.clean(super().format(record))


def start_log(log_path: Path, api_key: ApiKey) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(log_path, encoding="utf-8", delay=True)
    handler.setFormatter(CleanFormatter(api_key))
    logging.basicConfig(level=logging.INFO, handlers=[handler])
