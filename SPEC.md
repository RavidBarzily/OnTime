# Spec: prediction collector

First part of turn 1. The decisions and assumptions behind it are in INTERVIEW.md.

## 1. Goal and reason
**Goal:** a program that runs unattended on my computer, asks the data source for
the arrivals at 12 stops every 60 seconds, and saves every prediction and every
failure to a SQLite file.

**Reason:** the reliability figure in turn 3 needs history, and lost days cannot be
recovered. The history must allow two later measurements:

- **Prediction against last prediction:** how far a time shown in advance was from
  the last prediction seen for the same trip at the same stop.
- **Last prediction against plan:** how far that last prediction was from the
  planned time, for trips where a planned time was seen.

**Out of scope:** calculating reliability, stop search, showing arrivals, accounts,
and hosting on another machine.

## 2. Testable success criteria

### Collecting
1. Each round asks for every stop in the stops file, and rounds start 60 seconds
   apart.
2. In a 24 hour run, at least 99% of minutes have a round.
3. The collector never sends more than 30 requests in any 60 seconds, including
   retries.
4. Adding or removing a stop needs a change only in the stops file and a restart.

### Saving
5. Every call, including each retry, has one saved record with its stop, time and
   outcome.
6. A good answer with N arrivals saves N predictions linked to its call. With zero
   arrivals it is saved as good, with no predictions.
7. A planned time is saved when present and saved as missing when null or absent. It
   is never filled in from another value.
8. A timeout, a connection error, an HTTP error, invalid JSON and a failed format
   check are each saved as a failure with a distinct reason.
9. If any arrival in an answer is malformed, the call is a failure, none of its
   arrivals are saved as predictions, and its raw text is saved.
10. When one stop fails, the other 11 are still saved in the same round.

### Running
11. The collector starts at logon through Task Scheduler, without a console window.
12. If the process is killed, saved data stays readable, at most the current round
    is lost, and collection resumes within 5 minutes.
13. Starting a second collector while one is running does not create a second set of
    calls. The second one logs the reason and exits.

### Log and status
14. The collector writes its log to `data/collector.log`. Each failure line names
    the step that failed, the stop when there is one, and the reason.
15. One status command prints, for each stop, the time of the last good answer, the
    number of failures in the last 24 hours, and the gaps in the last 24 hours. Every
    failed call counts, including a failed retry. A gap is more than 3 minutes
    without a good answer. For a stop with no good answer yet, it starts at the
    stop's first call. A gap still open now is included.
16. The status command always prints the full path of the log file, even when the
    database is missing or cannot be read. In that case it also says so.
17. A stop with no good answer yet is shown as having none, not as an error or a
    made-up time.

### Repository
18. Git does not list the database, its side files or the log as files to commit.

### API key
19. When `IL_TRANSPORT_API_KEY` is set in `.env`, every call, including each retry,
    sends its value in the `X-API-Key` header.
20. When it is missing or empty, the collector runs without the header and logs that
    once per start, not once per round.
21. The key never appears in the screen output, the log, the database, the status
    report or a committed file. This includes error messages and saved raw text: if
    the key appears in either, it is replaced by a fixed marker first.
22. The limit in criterion 3 is the same with and without a key.

## 3. Architecture guidance

### Parts
Keep these responsibilities in separate files, within the limits in CLAUDE.md:

| Part | Responsibility |
|---|---|
| Settings and stops files | Stop codes, base address, interval, timeout, retry delay, gap length, file paths |
| API key | Loads the key from `.env` and removes it from any text to be logged or saved |
| Source client | Makes one call, with the key if there is one, and returns the body or a named failure |
| Format check | Decides whether an answer is good and extracts its predictions |
| Storage | Creates the tables, saves calls and predictions, answers status queries |
| Collector | Runs the rounds and retries |
| Status command | Prints the report, and only reads the database |

### Source
- Base address `https://api.ginzburg.io/il_transport`, endpoint
  `/siri/get_routes_for_stop/{stop_code}`.
- Read the key from `.env` with python-dotenv, under the name
  `IL_TRANSPORT_API_KEY`, and send it in the `X-API-Key` header. The key does not
  go in the settings file, the address or the scheduled task.
- Stops: 12006, 11009, 13197, 13196, 12017, 11008, 11001, 10030, 31078, 33512,
  17038 (train), 20711 (light rail).
- Run the 12 calls of a round in parallel, each with a 10 second timeout.
- Retry a failed call once, after 5 seconds. Do not retry HTTP 429 or a failed
  format check. Invalid JSON is retried; it is not a failed format check. Skip a
  retry if it would bring the last 60 seconds, plus the next round's calls, above 30
  requests. A round of 12 stops is then at most 18 requests.
- Do not follow redirects. Save a redirect as an HTTP error, so that the key cannot
  reach another host.
- A key that the HTTP library refuses, for example one with a line break, makes every
  call a connection error. A key of only spaces counts as empty.
- Keep the request limit across a restart: count the saved calls of the last 60 seconds,
  and wait before a round until it fits. Calls sent but not saved before a kill cannot
  be counted.
- Do not start with more stops than the request limit. Log the reason and exit with an
  error code.
- Use Python's standard library for HTTP and SQLite.

### Data
Two kinds of record:

- **Call:** stop code, request time, whether it was a retry, outcome, failure
  reason, HTTP status if any, the source's `response_time`, and the raw text if the
  call failed and a body arrived.
- **Prediction:** its call, and the values below.

| Saved value | Source field |
|---|---|
| Trip reference | `dated_vehicle_journey_ref` |
| Service date | `data_frame_ref` |
| Route id | `route.id` |
| Line name | `route.short_name` |
| Operator | `route.agency.name` |
| Vehicle number | `plate_number` |
| Departure from first stop | `origin_aimed_departure_time` |
| Planned time | `aimed_arrival_time` |
| Predicted time | `expected_arrival_time` |

- Save our own times in UTC, and source times exactly as received.
- Save a call and its predictions together, so that neither exists alone.
- Let the status command read while the collector writes.
- Save every sample, even if the prediction did not change. Delete nothing
  automatically.
- If saving a call fails, for example because the disk is full, log the step, the stop and
  the reason, and run the next round as usual. This is the one case where a call has only
  a log line and not the record that criterion 5 asks for.

### Status
- When a stop's first good answer comes more than 3 minutes after its first call, the time
  between them is a closed gap.

### Files and running
- The database is `data/ontime.db` and the log is `data/collector.log`.
- Before the first run, add `data/` to `.gitignore`. It is not covered today.
- Under Task Scheduler there is no console, so nothing important may go only to
  the screen.
- The scheduled task starts at logon and also repeats every 5 minutes without
  starting a second copy. This brings the collector back even when Windows does
  not count its end as a failure.
- Document the task's setup steps, so that it can be recreated.
- The lock that allows only one collector is on `data/collector.lock`.
- Log an unexpected error with its traceback, without the key, and exit with an error
  code. The scheduled task then starts the collector again.
- Log times are local times with the UTC offset.
- A broken `settings.toml` cannot be logged, because it holds the log path. It shows as an
  error code in Task Scheduler and as an error from the status command. A broken
  `stops.toml` is logged.

## 4. Validation

### Before building
Read `/openapi.json` and compare it with the checks below, especially which fields
may be null. If they disagree, stop and ask.

### Checking an answer
An answer is good only when all of these hold:

- It is valid JSON with `stop_info` and `incoming_routes`.
- `stop_info.code` equals the stop that was asked for.
- `incoming_routes` is a list. It may be empty.
- Every arrival has a route id.
- The predicted time and the planned time are each missing, or a valid time with a
  UTC offset.

Any other saved value may be missing: `response_time`, and an arrival's trip
reference, service date, line name, operator, vehicle number and first-stop
departure. It is then saved as missing and does not fail the answer. A field counts
as missing when it is null or absent. An empty line name also counts as missing.

A value that is present must have the type in `/openapi.json`, or the answer fails the
format check. The route id is an integer, `route.agency` is an object, and every other
saved value is text.

### Automated tests
- Write them from part 2, not from the code.
- Use saved example answers and a temporary database. Never call the real source.
- Cover at least: a good answer, an empty list, planned time present and null, one
  malformed arrival among good ones, the wrong stop code, each failure type, retry
  and no retry, one stop failing among 12, the request limit, a second collector,
  an open gap, and status with a missing database.
- For the key, use a made-up value and never the real `.env`. Cover at least: key
  present, missing and empty, the missing key logged once over several rounds, and
  the key absent from the log and database when an error message or an answer
  contains it.
- Ruff and the tests must pass.

### Checks on the real computer
1. Run for 10 minutes. Confirm 10 rounds, and compare one stop's saved values with
   a direct call made at the same time.
2. Disconnect the network for 5 minutes. Confirm the failures are saved and logged,
   and the status command shows the gap.
3. End the process in Task Manager. Confirm that collection resumes within 5
   minutes.
4. Restart the computer and log on. Confirm that collection resumes.
5. After 24 hours, check criterion 2 and record the size of the database file.

## 5. Pitfalls

### Meaning of the data
- **The last prediction is not an arrival.** It stands in for one. A trip can also
  leave the list because it was cancelled or the source dropped it.
- **A prediction may be only the timetable.** In the sample, trips not yet due to
  leave their first stop had a predicted time equal to the planned time. Save it,
  but do not describe it as live tracking.
- **The planned time disappears.** In the sample it was null once a trip was due to
  have left. Take it from earlier samples of the same trip.
- **Trip references may not be unique.** Their form varies widely. Match a trip at a
  stop on reference, service date and route id together.
- **A gap is not a missing bus.** Later calculations must leave out trips whose last
  minutes fall in a gap.
- **`response_time` has no UTC offset.** Do not treat it as UTC.
- **Vehicle number `99999` is a placeholder.** In the light rail sample, every trip
  not yet due to leave its first stop had it. Save it as received, but never use it
  to identify a vehicle.
- **Trains and light rail differ from buses.** This comes from one call to one stop of
  each kind. Trains had an empty line name, and the train number was both the vehicle
  number and the trip reference. Some train and light rail predicted times included
  seconds, while the bus times were in whole minutes. Light rail stop 20711 is one
  platform, so it may not cover the whole station.

### Running
- **Task Scheduler defaults can stop the collector.** Turn off the limit that ends a
  task after 3 days, and the options that stop it on battery power.
- **The working folder may differ under Task Scheduler.** Do not rely on it to find
  the settings, `.env`, the database or the log.
- **Logon is required.** After a Windows update restarts the computer, nothing is
  collected until I log on.
- **Sleep stops everything.** Turn it off in Windows, including when the lid closes.
- **The status command only helps when it is run.** Run it once a day.

### API key
- **Errors can contain the key.** Python's HTTP library can quote a malformed header
  value in its error message, for example a key with a stray line break. Clean the
  text before it is logged or saved, including tracebacks.
- **A redirect can leak the key.** The HTTP library may repeat the header to the new
  address. Never send the key to any host other than the source's.
- **A rejected key fails every call.** Save this as an HTTP error like any other. Do
  not switch to running without the key, because that would hide the problem.

### Limits
- **The request limit is shared.** The live app will use the same source from the
  same computer. A round normally uses 12 of the 30 requests a minute, or 18 when
  every call fails, because the skip rule then allows 6 retries.
- **The file grows fast.** The upper guess is about 450,000 predictions a day, if
  all stops are as busy as the sample around the clock.
- **A format change at the source fails every answer.** The raw text is kept so that
  the data can be recovered, but nothing is saved as predictions until the check is
  fixed.
