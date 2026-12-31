# OnTime
OnTime is a light web app without ads for public transport in Israel.
It shows live arrivals and says how far to trust them, for riders on phones.
Read FRAMING.md for the purpose and scope.

## Never
- Never open, read, print or log .env or any key. The app loads keys with
  python-dotenv. Refer to keys by name only.
- Never hide a failed call to the data source. Show it and record it.
- Never show a guessed arrival time or reliability. Say the data is missing.
- Never name another transit app or its company in any file or commit message.
- Never add a signature or attribution line, such as "Generated with Claude Code"
  or "Co-Authored-By", to a commit message or a pull request description.

## Process
- Before changing files, show a plan that lists each file and what will
  change in it. Wait for my approval.
- Change only the files in the approved plan.
- If the spec does not define a behavior, an output format or a data fact,
  stop and ask. Do not guess.
- Do not commit. I review and commit myself.
- When a rule or permission blocks an action, stop and tell me. Do not try
  another way.
- Change files only with the Edit or Write tool, never with a shell command
  or a script.

## Python standards
### Structure
- A function does one job and is at most 30 lines. A file covers one
  responsibility and is at most 200 lines.
- Code that appears twice becomes a function.
- Use a class only when two or more functions share the same data.
- Do not add parameters, classes or options that the spec does not need.
### Names
- snake_case for variables and functions, PascalCase for classes.
- One to three words that say what the value holds: curr_max, stop_name.
- Allowed short forms: curr, prev, max, min, idx, num. Write other words
  in full.
- Loop indexes are i, j, k, in that order. No other single-letter names.
- Booleans start with is_ or has_: is_valid.
### Readability
- No nested comprehensions, and no lambda inside map or filter.
- At most three levels of indentation inside a function.
- Type hints on every function parameter and return value.
- PEP 8 spacing, with a blank line between separate blocks.
- A comment explains why, never what, and is one line long.
### Efficiency
- No nested loop where a dict or set gives the same result.
- Compute a value once and reuse it.
- Run calls that do not depend on each other in parallel.
- Between equally efficient versions, choose the one a junior reads faster.
### Errors
- Wrap file and network calls in try/except. Catch the specific error.
- Log which step failed and the reason, with the logging module, not print.
- Never use a bare except or return an empty value to hide a failure.
- Use finally only to close a file or a connection.
### Project
- Stop lists and settings live in files, not in code.
- Ask before adding a dependency. python-dotenv is approved, and for
  development pytest, pytest-cov and ruff.
- Run Python with "py -3.13", not "python".

## Validation
- Check the format of every answer from the data source in code before
  storing or showing it. An answer that fails the check is recorded as a failure.
- Write tests from SPEC.md, not from the existing code.
- Never weaken or delete a test to make it pass.
- Every pull request must pass ruff and the tests in CI before merging.

## Lessons
Read LESSONS.md before starting. When I correct you, propose one line for
it: the rule, and why.
