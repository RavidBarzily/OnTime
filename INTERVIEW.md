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
