"""Reads settings.toml and stops.toml from the project folder."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class SettingsError(Exception):
    """A file that the program needs at start is missing or wrong."""


@dataclass(frozen=True)
class Settings:
    """The values in settings.toml, with full paths."""

    base_address: str
    interval_seconds: int
    timeout_seconds: int
    retry_delay_seconds: int
    request_limit: int
    gap_minutes: int
    database_path: Path
    log_path: Path


def read_toml(name: str) -> dict:
    try:
        text = (PROJECT_ROOT / name).read_text(encoding="utf-8")
        return tomllib.loads(text)
    except (OSError, ValueError) as error:
        raise SettingsError(f"{name} cannot be read: {error}") from error


def load_settings() -> Settings:
    values = read_toml("settings.toml")
    try:
        values["database_path"] = PROJECT_ROOT / values["database_path"]
        values["log_path"] = PROJECT_ROOT / values["log_path"]
        return Settings(**values)
    except (KeyError, TypeError) as error:
        raise SettingsError(f"settings.toml has wrong values: {error}") from error


def load_stops() -> list[int]:
    stop_codes = read_toml("stops.toml").get("stops")
    is_valid = isinstance(stop_codes, list) and all(
        type(stop_code) is int for stop_code in stop_codes
    )
    if not is_valid or not stop_codes:
        raise SettingsError("stops.toml needs a list named stops with stop codes")
    return stop_codes
