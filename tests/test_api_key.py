"""Criteria 19 to 21: the key is sent to the source and appears nowhere else."""

from urllib.error import URLError

import pytest

from tests.fakes import (
    SOURCE_HOST,
    Reply,
    answer_reply,
    empty_reply,
    example_answer,
)
from tests.harness import KEY_NAME, STOPS, CollectorProject

MADE_UP_KEY = "made-up-key-for-tests"
MARKER = "[API key removed]"


def written_text(project: CollectorProject) -> str:
    """Return everything the collector and the status command wrote."""
    captured = project.capsys.readouterr()
    texts = [captured.out, captured.err, project.status()]
    data_files = [path for path in project.log_path.parent.rglob("*") if path.is_file()]
    for path in data_files:
        texts.append(path.read_bytes().decode("utf-8", errors="replace"))
    return "\n".join(texts)


def test_key_is_sent_with_calls_and_retries(project: CollectorProject) -> None:
    project.write_key(MADE_UP_KEY)
    project.source.set_replies(12006, Reply(status=503))

    project.run()

    requests = project.source.requests
    assert len(requests) == len(STOPS) + 1
    assert {request.api_key for request in requests} == {MADE_UP_KEY}


@pytest.mark.parametrize(
    "env_text",
    [None, "OTHER_NAME=value", f"{KEY_NAME}=", f'{KEY_NAME}=""'],
    ids=["no_file", "no_name", "empty", "empty_quotes"],
)
def test_missing_key_is_logged_once_per_start(
    project: CollectorProject, env_text: str | None
) -> None:
    if env_text is not None:
        project.write_file(".env", env_text)

    project.run(rounds=3)

    assert {request.api_key for request in project.source.requests} == {None}
    assert len(project.source.requests) == 3 * len(STOPS)
    assert len(project.log_lines(KEY_NAME)) == 1

    project.run(rounds=3)
    assert len(project.log_lines(KEY_NAME)) == 2


def test_rejected_key_is_still_sent(project: CollectorProject) -> None:
    project.write_key(MADE_UP_KEY)
    project.source.set_replies(12006, Reply(status=401))

    project.run(rounds=3)

    assert {request.api_key for request in project.source.requests} == {MADE_UP_KEY}
    reasons = {call["failure_reason"] for call in project.calls(12006)}
    assert reasons == {"http_error"}


def test_key_in_an_error_message_is_removed(project: CollectorProject) -> None:
    project.write_key(MADE_UP_KEY)
    error = URLError(ConnectionRefusedError(f"refused with {MADE_UP_KEY}"))
    project.source.set_replies(12006, Reply(error=error))

    project.run()

    assert project.log_lines("stop=12006", "reason=connection_error")
    assert MADE_UP_KEY not in written_text(project)


@pytest.mark.parametrize(
    "reply",
    [
        Reply(status=500, body=f"error for {MADE_UP_KEY}"),
        Reply(body=f"not JSON {MADE_UP_KEY}"),
        Reply(body=f'{{"key": "{MADE_UP_KEY}"}}'),
    ],
    ids=["http_error", "invalid_json", "format_error"],
)
def test_key_in_saved_raw_text_is_replaced(
    project: CollectorProject, reply: Reply
) -> None:
    project.write_key(MADE_UP_KEY)
    project.source.set_replies(12006, reply)

    project.run()

    expected_text = reply.body.replace(MADE_UP_KEY, MARKER)
    assert {call["raw_text"] for call in project.calls(12006)} == {expected_text}
    assert MADE_UP_KEY not in written_text(project)


def test_key_in_a_good_answer_is_replaced(project: CollectorProject) -> None:
    project.write_key(MADE_UP_KEY)
    answer = example_answer(12006)
    answer["incoming_routes"][0]["plate_number"] = MADE_UP_KEY
    project.source.set_replies(12006, answer_reply(answer))

    project.run()

    vehicle_numbers = [
        prediction["vehicle_number"] for prediction in project.predictions(12006)
    ]
    assert MARKER in vehicle_numbers
    assert MADE_UP_KEY not in written_text(project)


def test_key_with_a_line_break_is_not_written(project: CollectorProject) -> None:
    # The HTTP library refuses this key and quotes it with the break escaped.
    project.write_key('"first-half-of-key\\nsecond-half-of-key"')

    project.run()

    all_text = written_text(project)
    assert {call["outcome"] for call in project.calls()} == {"failed"}
    assert "first-half-of-key" not in all_text
    assert "second-half-of-key" not in all_text


def test_redirect_does_not_carry_the_key_away(project: CollectorProject) -> None:
    project.write_key(MADE_UP_KEY)
    other_address = "https://elsewhere.example/siri/get_routes_for_stop/12006"
    redirect = Reply(status=302, location=other_address)
    project.source.set_replies(12006, redirect, empty_reply(12006))

    project.run()

    hosts_with_key = {
        request.host
        for request in project.source.requests
        if request.api_key is not None
    }
    assert hosts_with_key == {SOURCE_HOST}
    assert project.calls(12006)[0]["outcome"] == "failed"
