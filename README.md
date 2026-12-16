# Wallops launch bot + dashboard

Drop-in update: `wallops_scraper_v2.py` is your script with the dashboard hooked in.
Put all three .py files in the same folder as your current bot (replace the old
`wallops_scraper_v2.py`). No new packages needed.

## What changed in wallops_scraper_v2.py

- `main()` now runs inside `RunRecorder`, which records each run and rebuilds the page.
- `check_for_specific_launch_times()` returns a third value, `all_launches`
  (the full list, not just launches with times). It returns `None, None, None` on a fetch failure.
- `post_to_bluesky(..., run=None)` counts posts sent. Posting behavior is unchanged.
- New helpers near the top: `to_dashboard_launches()` converts your launch dicts
  (dropping nested-container repeats) and `_launch_start_datetime()` builds an exact start
  time only when date, clock time and timezone are all present.
- If the NASA page can't be fetched, the bot now skips posting (it used to post "No upcoming launches found") and the run is marked **failed**.
- A failed Bluesky post is also marked **failed** on the dashboard
  via `run.fail()`.

Everything else is untouched.

## Where files go

- Recorded data: `dashboard_data/` next to the script (override: `LAUNCHBOT_DATA_DIR`)
- Web page: `dashboard_site/` next to the script (override: `LAUNCHBOT_SITE_DIR`)

To serve it with lighttpd:

    sudo apt install lighttpd
    sudo mkdir -p /var/www/html/launchbot && sudo chown $USER /var/www/html/launchbot
    export LAUNCHBOT_SITE_DIR=/var/www/html/launchbot     # put this wherever you set BLUESKY_USERNAME

Then open `http://<pi-hostname>.local/launchbot/` from a device on your network.
Try it first by running the script once by hand; the page appears after the run.

## Health banner

Green = last run fine. Amber = warning (for example 0 launches found, which usually means
NASA changed the page). Red = last run failed, or no report for 36 hours (cron not running).
Change `STALE_HOURS` in `build_dashboard.py` to adjust.
