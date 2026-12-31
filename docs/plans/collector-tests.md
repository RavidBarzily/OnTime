# Plan: tests for the prediction collector

Approved on 31 December 2026 and carried out. This copy includes the two changes made
at approval and the points found while writing the tests. The build session needs it for
the names, columns and texts that the tests assume and SPEC.md does not define.

## Context
A later session writes the collector and cannot edit the tests, so the tests must state
what SPEC.md requires. If a test seems wrong or contradicts SPEC.md, stop and ask.

`openapi.json` disagreed with SPEC.md part 4, and SPEC.md disagreed with itself in two
places. These decisions settled it. SPEC.md now includes them, and INTERVIEW.md records
the questions.

| Subject | Decision the tests follow |
|---|---|
| Trip reference, service date, predicted time null or absent | Answer is good, field saved as missing. A predicted time that is present but invalid still fails the answer |
| Planned time absent | Saved as missing, same as null |
| `response_time` null or absent | Answer is good, saved as missing |
| Gap of a stop that never had a good answer | Starts at its first saved call |
| Failure count | Every failed call record, retries included |
| All 12 stops fail | At most 6 retries, so 18 requests in that round |
| Invalid JSON | Retried once. A failed format check is not |

Changes made at approval:
- `stop_info.code` must still equal the stop that was asked for.
- The tests must pass on Windows and on Linux, because CI runs them on GitHub Actions.
  Status tests must not depend on the computer's time zone.

## What the tests assume

### Modules (package `ontime/`, in the repository root)
| Module | What the tests use |
|---|---|
| `ontime.settings` | `PROJECT_ROOT: Path`. Every path is built from it when `main()` runs, not at import |
| `ontime.clock` | `utc_now() -> datetime` (UTC, aware), `sleep(seconds: float) -> None`, and `to_local(moment: datetime) -> datetime` (the computer's time zone) |
| `ontime.collector` | `main() -> None`, runs until stopped |
| `ontime.status` | `main() -> None`, prints the report |

`api_key`, `source_client`, `answer_check` and `storage` are suggested names for the other
parts in SPEC.md. Tests do not import them, so the build session is free there.

Rules the code must follow for the fakes to work:
- Call time only as `clock.utc_now()`, `clock.sleep()` and `clock.to_local()`, through the
  module. The status command uses `to_local` for every time it prints. The tests replace
  it with a fixed zone.
- Wait only in the main thread: run the 12 calls in parallel, wait once, run the retries in
  parallel, wait for the next round. The first round starts at once.
- Make HTTP calls with `urllib.request`. Tests replace `HTTPSHandler.https_open`, below
  redirect and error handling, so those run for real.
- `main()` releases the single-collector lock however it ends, because the tests restart
  the collector in the same process. The lock must work on Windows and on Linux.

### Files under `PROJECT_ROOT`
- `stops.toml`: `stops = [12006, ...]`
- `settings.toml`: `base_address`, `interval_seconds` 60, `timeout_seconds` 10,
  `retry_delay_seconds` 5, `request_limit` 30, `gap_minutes` 3,
  `database_path` "data/ontime.db", `log_path` "data/collector.log". A test compares the
  real file with exactly these keys and values.
- `.env`: tests write their own in a temporary folder, with a made-up key

### Tables
- `calls`: `id`, `stop_code`, `requested_at` (ISO, UTC), `is_retry` (0/1),
  `outcome` (`good`/`failed`), `failure_reason`, `http_status`, `response_time`, `raw_text`
- `predictions`: `id`, `call_id`, `trip_ref`, `service_date`, `route_id`, `line_name`,
  `operator`, `vehicle_number`, `origin_departure`, `planned_time`, `predicted_time`
- `stop_code` and `route_id` are integers. Missing is SQL NULL.
- `failure_reason` is `timeout`, `connection_error` (including a body that is cut off),
  `http_error`, `invalid_json` or `format_error`.

### Log lines
- Failure: contains `step=request stop=12006 reason=timeout`, then the detail. Invalid
  JSON and format errors use `step=check`. Each failed call has one such line.
- Second collector: one line containing `already running`.
- Missing key: one line per start containing `IL_TRANSPORT_API_KEY`.
- The key is replaced by `[API key removed]`.

### Status text
Times are in local time. Stops come from `stops.toml`, in that order. Gaps overlapping the
last 24 hours are listed with their true start.
```
Log file: C:\...\OnTime\data\collector.log

Stop 12006
  Last good answer: 2026-12-31 17:59:00
  Failures in the last 24 hours: 9
  Gaps in the last 24 hours: 2
    2026-12-31 14:02:00 to 2026-12-31 14:09:00
    2026-12-31 17:59:00 to now

Stop 11009
  Last good answer: none yet
  Failures in the last 24 hours: 0
  Gaps in the last 24 hours: 0
```
With no usable database, the log line is followed by `Database: missing` or
`Database: cannot be read`, and no stops are listed. An empty database file counts as
one that cannot be read.

## Criteria and tests
| # | Test | File |
|---|---|---|
| 1 | Every stop asked once per round; starts exactly 60 s apart, also with a slow stop; calls are parallel; timeout is 10 s | `test_collecting` |
| 2 | A simulated hour with one stop always timing out has a round every minute. **Real computer:** the 24 hour figure depends on sleep, Windows and the network | `test_collecting` |
| 3 | All stops failing for 10 rounds: never over 30 requests in any 60 s; first round is 18 | `test_retries` |
| 4 | Edit only `stops.toml`, restart, calls follow the new list | `test_collecting` |
| 5 | Saved calls match the requests sent: stop, time, retry flag, outcome | `test_saving` |
| 6 | N arrivals give N linked predictions with the source's exact values; empty list is good with none; a failed insert leaves neither call nor predictions | `test_saving` |
| 7 | Planned time present, null and absent; other nullable fields and an empty line name saved as missing | `test_saving` |
| 8 | Each failure type saved with its own reason, status and raw text when a body arrived | `test_failures` |
| 9 | One malformed arrival among good ones; wrong stop code; list missing or not a list; time invalid or without offset; route id missing | `test_failures` |
| 10 | One stop fails, 11 are saved in the same round | `test_failures` |
| 11 | Runs with no `stdout`/`stderr` and from another working folder. **Real computer:** Task Scheduler start at logon | `test_running` |
| 12 | Interrupted mid-round: earlier rounds readable, a new start resumes. **Real computer:** a real kill and the 5 minutes | `test_running` |
| 13 | Second `main()` during the first: no extra calls, reason logged, returns | `test_running` |
| 14 | Failure lines name step, stop and reason | `test_failures` |
| 15 | Last good time, failure count, closed gap, open gap, exactly 3 minutes is no gap, older than 24 hours excluded; status works while a writer holds the database, and changes nothing | `test_status` |
| 16 | Log path printed with a normal, missing and unreadable database; a missing one is not created | `test_status` |
| 17 | Stop with no good answer, and stop never called, show `none yet` | `test_status` |
| 18 | `git check-ignore` covers the database, `-wal`, `-shm`, `-journal`, the log and `.env` | `test_repository` |
| 19 | Header sent on calls and retries | `test_api_key` |
| 20 | Key missing or empty: no header, logged once over 3 rounds and again after a restart | `test_api_key` |
| 21 | Key absent from log, database files, screen and status when an error, a failed answer or a good answer contains it; key with a line break; redirect to another host never gets it. **By hand:** no committed file holds the real key, since tests may not read `.env` | `test_api_key` |
| 22 | Criterion 3 test runs with and without a key | `test_retries` |

Also in `test_retries`: retry once after 5 s for timeout, connection, HTTP and invalid JSON;
none for HTTP 429 or a format error. `test_api_key` checks that a rejected key keeps being
sent. `test_repository` checks the real `settings.toml` and that `stops.toml` is not empty.
It does not fix the 12 codes, because criterion 4 allows changing them.

## State before the build
- Ruff passes on `tests/`.
- Pytest: 132 tests, 130 failed and 2 passed, on Windows and on Ubuntu.
- 126 fail because the `ontime` package does not exist. 4 fail because `.gitignore` lacks
  `data/`, which SPEC.md leaves to the build.
- The fakes were checked against Python's real `urllib`. The tests' own expectations have
  not run against a working collector.

## Verification
1. `py -3.13 -m ruff check tests` and `py -3.13 -m ruff format --check tests`
2. `py -3.13 -m pytest tests`
3. The checks marked **Real computer** and **By hand** above, and SPEC.md part 4, "Checks
   on the real computer".
