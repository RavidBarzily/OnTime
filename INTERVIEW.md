# Interview: prediction collector

Held on 31 December 2026, before writing SPEC.md.

## Seen in the sample call
One call was made to `/siri/get_routes_for_stop/12006` at 16:53 Israel time.

- It returned HTTP 200 with `response_time`, `stop_info` and a list named
  `incoming_routes` with 26 arrivals, all buses.
- `aimed_arrival_time` (the planned time) was not always empty, which differs
  from the earlier samples. It was filled in 5 of the 26 arrivals. All 5 were due
  to leave their first stop later, and their planned time equalled the predicted
  time. The other 21 were already due to have left, and had null.
- Predicted times were in whole minutes.
- `response_time` had no UTC offset. The arrival times had one.

Not checked: the schema at `/openapi.json`, and stops for light rail or trains.

## Questions and answers

### 1. What should the saved history let you measure later?
Options: the prediction against the last prediction seen, the last prediction
against the planned time, or both.

**Answer:** Both.

### 2. How often should each of the 10 stops be sampled?
Options: every 30 seconds, every 60 seconds, or every 2 minutes.

**Answer:** Every 60 seconds.

### 3. When will the computer be on, and how should the collector start?
Options: on 24/7 with automatic start, only when in use with automatic start,
fixed hours, or started by hand.

**Answer:** On 24/7, with automatic start by Windows Task Scheduler at logon and a
restart after a crash.

### 4. If one arrival in an answer is malformed, what should be saved?
Options: fail the whole answer and keep its raw text, keep the good arrivals, or
fail the whole answer and keep only the reason.

**Answer:** Fail the whole answer and keep its raw text.

### 5. How should you find out that the collector stopped or only gets failures?
Options: a status command, a Windows notification, or a log file only.

**Answer:** A status command, run once a day.

### Added when approving the plan
Under Task Scheduler there is no console, so the collector writes its log to a
file in `data/`, and the status command shows that file's path.

### Added after SPEC.md was written
Two stops were added so that trains and light rail also get history: 17038 (train)
and 20711 (light rail). There are now 12 stops, so a round is 12 calls. This
replaces the 10 in question 2 and in assumption 1.

The collector sends an API key in the `X-API-Key` header, read from `.env` with
python-dotenv under the name `IL_TRANSPORT_API_KEY`. The key is never printed,
logged, saved in the database or committed, including inside error messages and raw
text. If it is missing, the collector runs without it and logs that once. The limit
stays at 30 requests in any 60 seconds. This replaces the earlier assumption that no
key is used.

One call was made to each new stop at 17:11 Israel time on 31 December 2026. Both
returned HTTP 200 and passed the format check in SPEC.md, read by eye:

- 17038 (train): 17 arrivals, 1 with a planned time. The line name was empty in all
  of them.
- 20711 (light rail): 13 arrivals, 8 with a planned time. Those 8 had the vehicle
  number `99999`.

From these calls it was decided that an empty line name is saved as missing, and
that `99999` is saved as received but treated as a placeholder.

A retry is skipped if it would bring the last 60 seconds, plus the next round's
calls, above 30 requests. This adds to assumption 2.

### Added before writing the tests
On 31 December 2026 `/openapi.json` was compared with SPEC.md, part 4. It allows null
or absent values in fields that SPEC.md required. SPEC.md also disagreed with itself
about retries. These six questions settled it, and SPEC.md was changed to match.

**1. An arrival's trip reference, service date or predicted time may be null or
absent. What should happen to the answer?**
Options: save the field as missing, fail the whole answer, or skip only that arrival.

**Answer:** Save it as missing. A predicted time that is present but invalid still
fails the answer. An absent planned time is also saved as missing.

**2. `response_time` may be absent. What should happen to the answer?**
Options: save it as missing, or fail the answer.

**Answer:** Save it as missing.

**3. From when should the gap of a stop with no good answer yet be counted?**
Options: from its first call, from 24 hours ago, or show no gap.

**Answer:** From its first call.

**4. How many failures is a failed call whose retry also fails?**
Options: two, or one.

**Answer:** Two. Every failed call record counts.

**5. How many retries are allowed when all 12 stops fail in one round?** The skip rule
allows 6, but SPEC.md also said that a round can use 24 requests.
Options: at most 6 retries, or all 12.

**Answer:** At most 6, so that round uses 18 requests.

**6. Should a call that returned invalid JSON be retried?** SPEC.md listed valid JSON
under the format check, which is not retried, but also listed it as its own failure.
Options: retry it, or do not retry it.

**Answer:** Retry it.

The answers to 1 and 2 replace the required fields in assumption 11. The answers to 5
and 6 add to assumption 2.

When approving the test plan, you added that the tests must pass on Windows and on
Linux, because CI runs them on GitHub Actions, and that the status tests must not
depend on the computer's time zone.

### Added when approving the build plan
On 31 December 2026, before the build, two more questions were asked about behavior that
SPEC.md did not define.

**1. Saving to the database fails while the collector runs, for example because the disk
is full or the file is locked. What should the collector do?**
Options: log and continue with the next round, or log and exit so that Task Scheduler
starts it again.

**Answer:** Log and continue.

**2. An optional value has the wrong type, for example an object or a number where the trip
reference, line name or operator should be text. What should happen to the answer?**
Options: fail the answer and keep its raw text, or save the value as text.

**Answer:** Fail the answer.

You also accepted these suggestions from the plan:

1. Redirects are never followed. A redirect is saved as an HTTP error.
2. A key that the HTTP library refuses is saved as a connection error. A key of only spaces
   counts as empty.
3. The request limit survives a restart, by counting the saved calls of the last 60
   seconds. A round that does not fit waits.
4. The collector does not start with more stops than the request limit.
5. An unexpected error is logged with its traceback, without the key, and the collector
   exits with an error code.
6. A closed gap before a stop's first good answer counts from its first call.
7. Log times are local times with the UTC offset.
8. A broken `settings.toml` cannot be logged. It shows as an error code in Task Scheduler
   and as an error from the status command. A broken `stops.toml` is logged.

You asked for the schema to be read again before the answer check was written. It agrees:
the trip reference, service date and three times are text or null, the vehicle number,
line name and operator are text, `response_time` is text, and the route id and stop code
are integers.

SPEC.md was changed to match, without changing its criteria.

## Assumptions
You did not say these. Correct any that are wrong before the build.

### Requests
1. The 10 calls of a round run in parallel, each with a 10 second timeout.
2. A failed call is retried once, 5 seconds later. HTTP 429 (too many requests)
   is not retried. An answer that fails the format check is not retried.
3. An empty key counts as missing, and "logs that once" means once per start. If the
   source rejects the key, the calls are saved as failures and the collector does
   not switch to running without it.
4. Python's standard library is enough for HTTP and SQLite. The only dependency is
   python-dotenv, which is already approved.

### Storage
5. Every sample is saved, even when the prediction did not change.
6. Nothing is deleted automatically.
7. Our own times are saved in UTC. Times from the source are saved as received.
8. The database is `data/ontime.db` and the log is `data/collector.log`.
9. The log holds starts, stops and failures, not every successful call.

### Validation
10. An empty arrival list is a good answer with zero arrivals, not a failure.
11. The required fields are those listed in SPEC.md, part 4. They come from one
    sample, so the build must compare them with `/openapi.json` first.

### Running and status
12. Only one collector runs at a time.
13. After a crash, collection resumes within 5 minutes.
14. A gap is more than 3 minutes without a good answer for a stop.
15. The status command shows times in the computer's local time.
16. In a 24 hour run, 99% of minutes having a round is good enough.
