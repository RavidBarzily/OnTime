"""Loads the API key and removes it from any text that is logged or saved."""

import json
from pathlib import Path

from dotenv import dotenv_values

from ontime.settings import SettingsError

KEY_NAME = "IL_TRANSPORT_API_KEY"
MARKER = "[API key removed]"


class ApiKey:
    """The key, if there is one, and every form in which it could be written."""

    def __init__(self) -> None:
        self.value: str | None = None
        self.written_forms: list[str] = []

    def load(self, env_path: Path) -> None:
        try:
            # Interpolation would change a key that contains a dollar sign.
            value = dotenv_values(env_path, interpolate=False).get(KEY_NAME)
        except (OSError, UnicodeDecodeError) as error:
            raise SettingsError(f".env cannot be read: {error}") from error

        if value and value.strip():
            self.value = value
            self.written_forms = list_written_forms(value.strip())

    def clean(self, text: str) -> str:
        for written_form in self.written_forms:
            text = text.replace(written_form, MARKER)
        return text


def list_written_forms(key: str) -> list[str]:
    """Return the key as it is and as error messages and JSON escape it."""
    header_bytes = key.encode("latin-1", errors="backslashreplace")
    return [key, repr(key)[1:-1], repr(header_bytes)[2:-1], json.dumps(key)[1:-1]]
