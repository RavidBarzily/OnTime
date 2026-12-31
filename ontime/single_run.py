"""Makes sure that only one collector runs at a time."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path


class AlreadyRunningError(Exception):
    """Another collector holds the lock."""


@contextmanager
def hold_lock(lock_path: Path) -> Iterator[None]:
    """Hold the lock until the block ends or the process is killed."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    # A SQLite lock works the same on Windows and Linux and ends with the process.
    with closing(
        sqlite3.connect(lock_path, timeout=0, isolation_level=None)
    ) as connection:
        try:
            connection.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                raise
            raise AlreadyRunningError from error
        yield
