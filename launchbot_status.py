"""Run recorder for the Wallops launch bot.

Wrap the bot's main work in `RunRecorder`. It records whether the run
succeeded, how long it took, how many launches were found and how many posts
were sent, then rebuilds the static dashboard page. It records the run even
when the bot crashes (the exception is logged and re-raised).

Standard library only; works on old Python 3 versions (3.6+).

    from launchbot_status import RunRecorder

    with RunRecorder("/home/pi/launchbot/data", "/var/www/html") as run:
        launches = scrape_launches()          # your existing code
        run.save_launches(launches)           # list of dicts, see below
        for launch in new_launches:
            post_to_bluesky(launch)
            run.posts_sent += 1
        # run.warn("something odd but not fatal")  # optional

Each launch is a dict with:
    name      (str, required)
    time      (datetime, or ISO 8601 string)  - launch time if known
    when_text (str)   - human wording like "Dec 19, 5:30 AM" if no exact time
    status    (str)   - "Go", "Scheduled", "Scrubbed", ...
    details   (str)   - optional extra line
    url       (str)   - optional link
"""

import json
import os
import traceback
from datetime import datetime, timezone

MAX_RUNS = 60  # how many past runs to keep


def _now():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.replace(microsecond=0).isoformat()


def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json_atomic(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
    os.replace(tmp, path)


def _normalize_launch(raw):
    """Return a clean, JSON-safe launch dict."""
    out = {"name": str(raw.get("name") or "Unnamed launch")}
    t = raw.get("time")
    if isinstance(t, datetime):
        if t.tzinfo is None:
            t = t.astimezone()  # naive -> assume the Pi's local timezone
        out["time"] = _iso(t)
    elif t:
        out["time"] = str(t)
    for key in ("when_text", "status", "details", "url"):
        if raw.get(key):
            out[key] = str(raw[key])
    return out


class RunRecorder:
    def __init__(self, data_dir, site_dir=None, build=True):
        self.data_dir = data_dir
        self.site_dir = site_dir
        self.build = build
        self.posts_sent = 0
        self.launches_found = None
        self.warnings = []
        self._launches = None
        self._failure = None

    # --- API used by the bot -------------------------------------------
    def save_launches(self, launches):
        """Record the scraped launch list (also sets launches_found)."""
        self._launches = [_normalize_launch(x) for x in launches]
        self.launches_found = len(self._launches)

    def warn(self, message):
        self.warnings.append(str(message))

    def fail(self, message):
        """Mark the run failed without raising (for steps that log and carry on)."""
        if self._failure is None:
            self._failure = str(message)[:500]

    # --- context manager -------------------------------------------------
    def __enter__(self):
        os.makedirs(self.data_dir, exist_ok=True)
        self._started = _now()
        return self

    def __exit__(self, exc_type, exc, tb):
        finished = _now()
        error = None
        if exc_type is not None:
            status = "failed"
            last = traceback.format_exception_only(exc_type, exc)[-1].strip()
            error = last[:500]
        elif self._failure:
            status = "failed"
            error = self._failure
        else:
            if self.launches_found == 0:
                self.warn("0 launches found (none scheduled, or the NASA "
                          "page layout changed)")
            status = "warning" if self.warnings else "ok"

        run = {
            "started": _iso(self._started),
            "finished": _iso(finished),
            "duration_s": round((finished - self._started).total_seconds(), 1),
            "status": status,
            "launches_found": self.launches_found,
            "posts_sent": self.posts_sent,
            "warnings": self.warnings,
            "error": error,
        }

        runs_path = os.path.join(self.data_dir, "runs.json")
        runs = _read_json(runs_path, [])
        runs.append(run)
        write_json_atomic(runs_path, runs[-MAX_RUNS:])

        # Only replace the launch list after a successful scrape that found
        # something, so a failed or empty run keeps showing the last good data.
        if self._launches and exc_type is None:
            write_json_atomic(
                os.path.join(self.data_dir, "launches.json"),
                {"updated": _iso(finished), "launches": self._launches},
            )

        if self.build and self.site_dir:
            try:
                import build_dashboard
                build_dashboard.build(self.data_dir, self.site_dir)
            except Exception:  # never let the dashboard break the bot
                traceback.print_exc()

        return False  # re-raise any exception from the bot
