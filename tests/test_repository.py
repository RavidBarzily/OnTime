"""Criterion 18, and the settings files that SPEC.md describes."""

import importlib
import subprocess
import tomllib

import pytest

from tests.harness import REPOSITORY_ROOT, SETTINGS


@pytest.mark.parametrize(
    "path",
    [
        "data/ontime.db",
        "data/ontime.db-wal",
        "data/ontime.db-shm",
        "data/ontime.db-journal",
        "data/collector.log",
        ".env",
    ],
)
def test_git_ignores_private_and_generated_files(path: str) -> None:
    result = subprocess.run(
        ["git", "check-ignore", "--quiet", path], cwd=REPOSITORY_ROOT, check=False
    )

    assert result.returncode == 0, f"{path} is not ignored"


def test_settings_file_holds_the_values_in_the_spec() -> None:
    settings_module = importlib.import_module("ontime.settings")
    settings_text = (REPOSITORY_ROOT / "settings.toml").read_text(encoding="utf-8")

    assert settings_module.PROJECT_ROOT == REPOSITORY_ROOT
    assert tomllib.loads(settings_text) == SETTINGS


def test_stops_file_lists_each_stop_once() -> None:
    importlib.import_module("ontime.settings")
    stops_text = (REPOSITORY_ROOT / "stops.toml").read_text(encoding="utf-8")

    # The codes are not fixed here: adding a stop must need only the stops file.
    stop_codes = tomllib.loads(stops_text)["stops"]
    assert stop_codes
    assert len(set(stop_codes)) == len(stop_codes)
