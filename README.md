# OnTime

A light web app without ads for public transport in Israel. It shows live arrivals and
says how far to trust them. [FRAMING.md](FRAMING.md) has the purpose and scope.

The live data comes from Benyamin Ginzburg's Israel public transport API,
`https://api.ginzburg.io/il_transport`.

So far there is one part: the **prediction collector**. Every 60 seconds it asks for the
arrivals at the stops in `stops.toml`, and saves every prediction and every failure to
`data/ontime.db`. [SPEC.md](SPEC.md) describes it.

## Setup
You need Windows and Python 3.13. Run the commands in PowerShell, in this folder.

1. Install the dependencies:
   ```powershell
   py -3.13 -m pip install -r requirements.txt
   ```
2. Create a file named `.env` with the API key. Git ignores this file. Without a key, the
   collector still runs, and logs that once per start.
   ```
   IL_TRANSPORT_API_KEY=your-key
   ```
3. Turn off sleep in the Windows power settings, including when the lid closes. Nothing is
   collected while the computer sleeps.
4. Register the task:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\register_task.ps1
   ```
   If access is denied, run it in a PowerShell window opened as administrator, with the
   same Windows user.

Collection starts within 5 minutes of step 4, without a window. The task runs only while
you are logged on.

### The scheduled task
The script creates a task named `OnTime collector`. To create it by hand, use these values:

| Setting | Value |
|---|---|
| Program | `pythonw.exe` in the Python 3.13 folder |
| Arguments | `-m ontime.collector` |
| Start in | This folder |
| Triggers | At your logon, and every 5 minutes without an end |
| If already running | Do not start a new instance |
| Time limit | None |
| Battery | Start on battery, and do not stop on battery |
| Run as | You, only when logged on, without highest privileges |

After changing `stops.toml`, `settings.toml` or `.env`, restart the collector:
```powershell
Stop-ScheduledTask -TaskName 'OnTime collector'
Start-ScheduledTask -TaskName 'OnTime collector'
```

To remove the task:
```powershell
Unregister-ScheduledTask -TaskName 'OnTime collector'
```

## Status
Run this once a day:
```powershell
py -3.13 -m ontime.status
```
It prints the path of the log and, for each stop, the last good answer, and the failures
and gaps of the last 24 hours. If nothing is collected and the log says nothing, look at
Last Run Result in Task Scheduler. A broken `settings.toml` shows only there and in this
command.

## Checks on the real computer
The automated tests cannot cover these.

1. **Values:** run for 10 minutes. Confirm 10 rounds, and compare one stop's saved values
   with a direct call made at the same time.
2. **Network:** disconnect it for 5 minutes. Confirm that the failures are saved and logged,
   and that the status command shows the gap.
3. **Kill:** end `pythonw.exe` in Task Manager. Confirm that collection resumes within 5
   minutes.
4. **Restart:** restart the computer and log on. Confirm that collection resumes.
5. **A full day:** after 24 hours, confirm that at least 99% of minutes have a round, and
   record the size of `data/ontime.db`.

This prints the number of minutes with a round in the last 24 hours. 99% is 1426 of 1440:
```powershell
py -3.13 -c "import sqlite3; print(sqlite3.connect('file:data/ontime.db?mode=ro', uri=True).execute('SELECT COUNT(DISTINCT substr(requested_at, 1, 16)) FROM calls WHERE is_retry = 0 AND datetime(requested_at) > datetime(\'now\', \'-1 day\')').fetchone()[0])"
```

Before each push, check that no file known to Git holds the key. This prints `True` when
the key was not found, and never prints the key:
```powershell
py -3.13 -c "import subprocess, dotenv; key = dotenv.dotenv_values('.env', interpolate=False)['IL_TRANSPORT_API_KEY']; print(subprocess.run(['git', 'grep', '-qF', '-e', key]).returncode == 1)"
```

## Development
```powershell
py -3.13 -m pip install -r requirements-dev.txt
py -3.13 -m ruff check .
py -3.13 -m ruff format --check .
py -3.13 -m pytest tests --cov=ontime --cov-fail-under=85
```
The tests use a fake clock and a fake source. They never call the real one. GitHub Actions
runs the same checks on every pull request and on every push to `main`.
