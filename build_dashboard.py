#!/usr/bin/env python3
"""Build the static launch bot dashboard (one self-contained index.html).

    python3 build_dashboard.py DATA_DIR SITE_DIR
    python3 build_dashboard.py --demo          # sample data in ./demo_site

Reads DATA_DIR/runs.json and DATA_DIR/launches.json (written by
launchbot_status.RunRecorder) and writes SITE_DIR/index.html plus
SITE_DIR/status.json. The page is static; the countdown and the
"has the cron job reported lately?" check run in the viewer's browser, so a
cron job that stops running still turns the page red.
"""

import json
import os
import sys
from datetime import datetime, timedelta, timezone

from launchbot_status import _read_json, write_json_atomic

PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Wallops Launch Bot</title>
<style>
  :root {
    --bg:#0b1020; --panel:#141b32; --panel2:#1b2442; --line:#2a3560;
    --text:#e8ecf8; --muted:#9aa6c8;
    --ok:#3ddc97; --warn:#ffc857; --bad:#ff6b6b; --idle:#8b95b5; --accent:#7aa2ff;
  }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--text);
         font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }
  .wrap { max-width:960px; margin:0 auto; padding:20px 16px 48px; }
  h1 { font-size:1.3rem; margin:0 0 4px; }
  h2 { font-size:.8rem; letter-spacing:.08em; text-transform:uppercase;
       color:var(--muted); margin:28px 0 10px; }
  .sub { color:var(--muted); font-size:.9rem; }
  .banner { display:flex; gap:14px; align-items:center; margin:16px 0;
            padding:14px 18px; border-radius:12px; border:1px solid var(--line);
            border-left-width:8px; background:var(--panel); }
  .banner .icon { font-size:1.6rem; font-weight:700; width:1.6em; text-align:center; }
  .banner .title { font-weight:700; font-size:1.1rem; }
  .banner .detail { color:var(--muted); font-size:.92rem; }
  .s-ok { border-left-color:var(--ok); }   .s-ok .icon { color:var(--ok); }
  .s-warning { border-left-color:var(--warn); } .s-warning .icon { color:var(--warn); }
  .s-failed, .s-stale { border-left-color:var(--bad); }
  .s-failed .icon, .s-stale .icon { color:var(--bad); }
  .s-idle { border-left-color:var(--idle); } .s-idle .icon { color:var(--idle); }

  .next { background:linear-gradient(135deg,var(--panel),var(--panel2));
          border:1px solid var(--line); border-radius:14px; padding:22px; }
  .next .name { font-size:1.4rem; font-weight:700; }
  .next .when { color:var(--muted); margin-top:2px; }
  .count { font:700 2.6rem/1.1 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
           margin:14px 0 6px; letter-spacing:.02em; }
  .count small { font-size:1rem; color:var(--muted); font-weight:400; }
  .pill { display:inline-block; padding:2px 10px; border-radius:999px; font-size:.8rem;
          font-weight:600; border:1px solid currentColor; }
  .p-ok { color:var(--ok); } .p-warn { color:var(--warn); }
  .p-bad { color:var(--bad); } .p-idle { color:var(--idle); }

  .tiles { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:10px; }
  .tile { background:var(--panel); border:1px solid var(--line); border-radius:10px;
          padding:12px 14px; }
  .tile .k { color:var(--muted); font-size:.78rem; }
  .tile .v { font-size:1.3rem; font-weight:700; margin-top:2px; }
  .tile .s { color:var(--muted); font-size:.78rem; }

  table { width:100%; border-collapse:collapse; background:var(--panel);
          border:1px solid var(--line); border-radius:10px; overflow:hidden; }
  th, td { text-align:left; padding:9px 12px; font-size:.9rem;
           border-bottom:1px solid var(--line); vertical-align:top; }
  th { color:var(--muted); font-weight:600; font-size:.78rem; background:var(--panel2); }
  tr:last-child td { border-bottom:0; }
  .tablewrap { overflow-x:auto; }
  .muted { color:var(--muted); }
  .err { color:var(--bad); font-size:.82rem; }
  .warnmsg { color:var(--warn); font-size:.82rem; }

  .strip { display:flex; flex-wrap:wrap; gap:4px; }
  .sq { width:22px; height:22px; border-radius:5px; display:flex; align-items:center;
        justify-content:center; font-size:.78rem; font-weight:800; color:#0b1020; }
  .sq.ok { background:var(--ok); } .sq.warning { background:var(--warn); }
  .sq.failed { background:var(--bad); }
  footer { margin-top:32px; color:var(--muted); font-size:.8rem; }
  noscript { color:var(--warn); }
</style>
</head>
<body>
<div class="wrap">
  <h1>Wallops Launch Bot</h1>
  <div class="sub" id="built"></div>
  <noscript>This page needs JavaScript for the countdown and health check.</noscript>

  <div class="banner s-idle" id="banner" role="status">
    <div class="icon" id="b-icon">…</div>
    <div><div class="title" id="b-title"></div><div class="detail" id="b-detail"></div></div>
  </div>

  <h2>Next launch</h2>
  <div class="next" id="next"></div>

  <h2>Last run</h2>
  <div class="tiles" id="tiles"></div>

  <h2>Upcoming launches</h2>
  <div class="tablewrap"><table id="launches"></table></div>
  <div class="sub" id="launches-note" style="margin-top:6px"></div>

  <h2>Run history</h2>
  <div class="strip" id="strip" aria-label="Recent runs, oldest to newest"></div>
  <div class="sub" style="margin:6px 0 12px">
    ✓ ok &nbsp; ! warning &nbsp; ✕ failed &nbsp;(oldest → newest)</div>
  <div class="tablewrap"><table id="runs"></table></div>

  <footer>Static page generated on the Pi after each cron run. Data stays on your network.</footer>
</div>

<script>
const D = __DATA__;
const STALE_HOURS = 36;      // cron runs daily; flag red if nothing for this long
const runs = D.runs || [];
const launches = (D.launches && D.launches.launches) || [];
const $ = id => document.getElementById(id);

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
}
function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }
function fmtDate(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return String(iso);
  return d.toLocaleString(undefined, {weekday:'short', month:'short', day:'numeric',
    hour:'numeric', minute:'2-digit', timeZoneName:'short'});
}
function ago(ms) {
  const s = Math.max(0, Math.round(ms / 1000));
  if (s < 90) return s + 's';
  const m = Math.round(s / 60);
  if (m < 90) return m + ' min';
  const h = Math.round(m / 60);
  if (h < 48) return h + ' h';
  return Math.round(h / 24) + ' days';
}
function statusClass(text) {
  const t = (text || '').toLowerCase();
  if (/scrub|cancel/.test(t)) return 'p-bad';
  if (/delay|slip|hold|no.?go|postpone|tbd/.test(t)) return 'p-warn';
  if (/go|on.?time|confirm|nominal/.test(t)) return 'p-ok';
  return 'p-idle';
}

/* ---------- health banner ---------- */
function renderBanner() {
  const b = $('banner');
  let cls = 's-idle', icon = '…', title = 'No runs recorded yet', detail = 'The bot has not reported in.';
  if (runs.length) {
    const last = runs[runs.length - 1];
    const age = Date.now() - Date.parse(last.finished);
    if (age > STALE_HOURS * 3600e3) {
      cls = 's-stale'; icon = '✕';
      title = 'Cron job has not reported in ' + ago(age);
      detail = 'Expected a run at least every ' + STALE_HOURS + ' hours. Last report: ' + fmtDate(last.finished) + '.';
    } else if (last.status === 'failed') {
      cls = 's-failed'; icon = '✕'; title = 'Last run failed ' + ago(age) + ' ago';
      detail = last.error || 'No error message recorded.';
    } else if (last.status === 'warning') {
      cls = 's-warning'; icon = '!'; title = 'Last run finished with warnings (' + ago(age) + ' ago)';
      detail = (last.warnings || []).join(' · ');
    } else {
      cls = 's-ok'; icon = '✓'; title = 'All good: last run succeeded ' + ago(age) + ' ago';
      detail = (last.launches_found == null ? 'Run completed' :
        last.launches_found + ' launch' + (last.launches_found === 1 ? '' : 'es') + ' found') +
        ', ' + last.posts_sent + ' post' + (last.posts_sent === 1 ? '' : 's') + ' sent.';
    }
  }
  b.className = 'banner ' + cls;
  $('b-icon').textContent = icon;
  $('b-title').textContent = title;
  $('b-detail').textContent = detail;
}

/* ---------- next launch + countdown ---------- */
function upcoming() {
  const cutoff = Date.now() - 2 * 3600e3;   // keep a launch listed for 2 h after T-0
  return launches.filter(l => l.time && Date.parse(l.time) >= cutoff)
                 .sort((a, b) => Date.parse(a.time) - Date.parse(b.time));
}
function dur(x) { return (Math.round(x * 10) / 10) + ' s'; }
function pad(n) { return String(n).padStart(2, '0'); }
function countdownText(target) {
  let diff = Math.round((target - Date.now()) / 1000);
  const sign = diff >= 0 ? 'T−' : 'T+';
  diff = Math.abs(diff);
  const d = Math.floor(diff / 86400), h = Math.floor(diff % 86400 / 3600),
        m = Math.floor(diff % 3600 / 60), s = diff % 60;
  return sign + ' ' + (d ? d + 'd ' : '') + pad(h) + ':' + pad(m) + ':' + pad(s);
}
let countNode = null, countTarget = null;
function renderNext() {
  const box = $('next');
  clear(box);
  const list = upcoming();
  if (!list.length) {
    box.appendChild(el('div', 'name', 'No upcoming launches found'));
    const undated = launches.find(l => !l.time);
    box.appendChild(el('div', 'when', undated
      ? 'Next listed: ' + undated.name + (undated.when_text ? ' (' + undated.when_text + ')' : '') + ' — exact time not published.'
      : 'Nothing is on the schedule the bot could read.'));
    countNode = null;
    return;
  }
  const n = list[0];
  box.appendChild(el('div', 'name', n.name));
  box.appendChild(el('div', 'when', fmtDate(n.time)));
  countNode = el('div', 'count');
  countTarget = Date.parse(n.time);
  box.appendChild(countNode);
  if (n.status) box.appendChild(el('span', 'pill ' + statusClass(n.status), n.status));
  if (n.details) box.appendChild(el('div', 'when', n.details));
  tick();
}
function tick() {
  if (countNode) countNode.textContent = countdownText(countTarget);
}

/* ---------- tiles ---------- */
function tile(k, v, s) {
  const t = el('div', 'tile');
  t.appendChild(el('div', 'k', k));
  t.appendChild(el('div', 'v', v));
  if (s) t.appendChild(el('div', 's', s));
  return t;
}
function renderTiles() {
  const box = $('tiles'); clear(box);
  if (!runs.length) { box.appendChild(tile('Last run', '—', 'no data yet')); return; }
  const last = runs[runs.length - 1];
  const okCount = runs.filter(r => r.status !== 'failed').length;
  box.appendChild(tile('Finished', fmtDate(last.finished)));
  box.appendChild(tile('Result', last.status.toUpperCase()));
  box.appendChild(tile('Took', dur(last.duration_s)));
  box.appendChild(tile('Launches found', last.launches_found == null ? '—' : String(last.launches_found)));
  box.appendChild(tile('Posts sent', String(last.posts_sent)));
  box.appendChild(tile('Reliability', Math.round(100 * okCount / runs.length) + '%',
                       'last ' + runs.length + ' runs, no failures'));
}

/* ---------- launches table ---------- */
function renderLaunches() {
  const t = $('launches'); clear(t);
  const head = el('tr');
  ['Mission', 'When', 'Status'].forEach(h => head.appendChild(el('th', '', h)));
  t.appendChild(head);
  const list = launches.slice().sort((a, b) =>
    (a.time ? Date.parse(a.time) : Infinity) - (b.time ? Date.parse(b.time) : Infinity));
  if (!list.length) {
    const r = el('tr'); const c = el('td', 'muted', 'No launches recorded.'); c.colSpan = 3;
    r.appendChild(c); t.appendChild(r);
  }
  list.forEach(l => {
    const r = el('tr');
    const name = el('td');
    if (l.url && /^https?:\/\//.test(l.url)) {
      const a = el('a', '', l.name); a.href = l.url; a.style.color = 'var(--accent)'; name.appendChild(a);
    } else name.textContent = l.name;
    if (l.details) name.appendChild(el('div', 'muted', l.details));
    r.appendChild(name);
    r.appendChild(el('td', '', l.time ? fmtDate(l.time) : (l.when_text || 'TBD')));
    const st = el('td');
    if (l.status) st.appendChild(el('span', 'pill ' + statusClass(l.status), l.status));
    r.appendChild(st);
    t.appendChild(r);
  });
  const upd = D.launches && D.launches.updated;
  $('launches-note').textContent = upd ? 'Launch list as of the last good run: ' + fmtDate(upd) : '';
}

/* ---------- run history ---------- */
function renderRuns() {
  const strip = $('strip'); clear(strip);
  runs.slice(-30).forEach(r => {
    const sq = el('div', 'sq ' + r.status, r.status === 'ok' ? '✓' : r.status === 'warning' ? '!' : '✕');
    sq.title = fmtDate(r.finished) + ' — ' + r.status + (r.error ? ': ' + r.error : '');
    strip.appendChild(sq);
  });
  const t = $('runs'); clear(t);
  const head = el('tr');
  ['Finished', 'Result', 'Took', 'Found', 'Posted', 'Notes'].forEach(h => head.appendChild(el('th', '', h)));
  t.appendChild(head);
  runs.slice(-12).reverse().forEach(r => {
    const row = el('tr');
    row.appendChild(el('td', '', fmtDate(r.finished)));
    row.appendChild(el('td', '', (r.status === 'ok' ? '✓ ' : r.status === 'warning' ? '! ' : '✕ ') + r.status));
    row.appendChild(el('td', '', dur(r.duration_s)));
    row.appendChild(el('td', '', r.launches_found == null ? '—' : String(r.launches_found)));
    row.appendChild(el('td', '', String(r.posts_sent)));
    const notes = el('td');
    if (r.error) notes.appendChild(el('div', 'err', r.error));
    (r.warnings || []).forEach(w => notes.appendChild(el('div', 'warnmsg', w)));
    row.appendChild(notes);
    t.appendChild(row);
  });
}

$('built').textContent = 'Page built ' + fmtDate(D.built);
renderBanner(); renderNext(); renderTiles(); renderLaunches(); renderRuns();
setInterval(tick, 1000);
setInterval(() => { renderBanner(); renderNext(); }, 60000);   // re-check staleness / roll to next launch
setTimeout(() => location.reload(), 15 * 60 * 1000);           // pick up fresh files after a cron run
</script>
</body>
</html>
"""


def build(data_dir, site_dir):
    runs = _read_json(os.path.join(data_dir, "runs.json"), [])
    launches = _read_json(os.path.join(data_dir, "launches.json"), {})
    built = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    data = {"built": built, "runs": runs, "launches": launches}

    # "</" is escaped so scraped text can never close the <script> tag early.
    blob = json.dumps(data).replace("</", "<\\/")
    html = PAGE.replace("__DATA__", blob)

    os.makedirs(site_dir, exist_ok=True)
    tmp = os.path.join(site_dir, "index.html.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(html)
    os.replace(tmp, os.path.join(site_dir, "index.html"))

    last = runs[-1] if runs else None
    write_json_atomic(os.path.join(site_dir, "status.json"), {
        "built": built,
        "last_run": last,
        "next_launches": (launches.get("launches") or [])[:3],
    })


def make_demo(data_dir):
    """Write realistic sample data so you can preview the page."""
    os.makedirs(data_dir, exist_ok=True)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    runs = []
    for i in range(30, 0, -1):
        end = (now - timedelta(days=i - 1, hours=2)).replace(hour=11, minute=0)
        if end > now - timedelta(hours=1):
            end = now - timedelta(hours=3)
        run = {"started": (end - timedelta(seconds=4)).isoformat(),
               "finished": end.isoformat(), "duration_s": round(3.8 + (i % 4) * 0.7, 1),
               "status": "ok", "launches_found": 3, "posts_sent": 1 if i % 6 == 0 else 0,
               "warnings": [], "error": None}
        if i == 17:
            run.update(status="failed", launches_found=None,
                       error="KeyError: 'Launch Date' (NASA changed a field label)")
        if i == 9:
            run.update(status="warning", launches_found=0,
                       warnings=["0 launches found (none scheduled, or the NASA page layout changed)"])
        runs.append(run)
    write_json_atomic(os.path.join(data_dir, "runs.json"), runs)
    write_json_atomic(os.path.join(data_dir, "launches.json"), {
        "updated": runs[-1]["finished"],
        "launches": [
            {"name": "Demo Mission A (Antares)", "status": "Go",
             "time": (now + timedelta(days=2, hours=5, minutes=17)).isoformat(),
             "details": "Pad 0A, Wallops Island"},
            {"name": "Demo Mission B (Electron)", "status": "Delayed",
             "time": (now + timedelta(days=9, hours=1)).isoformat()},
            {"name": "Demo Mission C (sounding rocket)", "status": "Scheduled",
             "when_text": "Late January, time TBD"},
        ]})


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--demo":
        here = os.path.dirname(os.path.abspath(__file__))
        make_demo(os.path.join(here, "demo_data"))
        build(os.path.join(here, "demo_data"), os.path.join(here, "demo_site"))
        print("Demo page: demo_site/index.html")
    elif len(sys.argv) == 3:
        build(sys.argv[1], sys.argv[2])
        print("Built", os.path.join(sys.argv[2], "index.html"))
    else:
        sys.exit(__doc__)
