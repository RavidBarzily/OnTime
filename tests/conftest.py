"""Fixtures that keep every test off the network and off the real clock."""

import socket
import time
import urllib.request
from pathlib import Path

import pytest

from tests.fakes import FakeClock, FakeResponse, FakeSource
from tests.harness import KEY_NAME, CollectorProject


def refuse_network(*_args: object, **_options: object) -> None:
    raise AssertionError("A test tried to use the real network.")


def refuse_waiting(_seconds: float) -> None:
    raise AssertionError("A test tried to really wait. Use ontime.clock.sleep.")


@pytest.fixture(autouse=True)
def isolated_computer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket.socket, "connect", refuse_network)
    monkeypatch.setattr(socket, "create_connection", refuse_network)
    monkeypatch.setattr(time, "sleep", refuse_waiting)
    # Setting it first makes monkeypatch remove whatever a test leaves behind.
    monkeypatch.setenv(KEY_NAME, "")
    monkeypatch.delenv(KEY_NAME)


@pytest.fixture
def source(monkeypatch: pytest.MonkeyPatch) -> FakeSource:
    fake_source = FakeSource(FakeClock())

    def open_fake(_handler: object, request: urllib.request.Request) -> FakeResponse:
        return fake_source.open(request)

    monkeypatch.setattr(urllib.request.HTTPSHandler, "https_open", open_fake)
    monkeypatch.setattr(urllib.request.HTTPHandler, "http_open", open_fake)
    return fake_source


@pytest.fixture
def project(
    tmp_path: Path,
    source: FakeSource,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> CollectorProject:
    root = tmp_path / "project"
    root.mkdir()
    return CollectorProject(root, source, monkeypatch, capsys)
