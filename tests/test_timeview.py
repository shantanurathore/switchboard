"""Tests for static/timeview.js (the time shortcuts), run in Node.

Skipped when Node isn't installed: it's only needed to test this browser code.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

TIMEVIEW = Path(__file__).parents[1] / "switchboard" / "static" / "timeview.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")


def run_js(body: str, tz: str = "America/New_York"):
    """Run `body` with timeview.js loaded as `tv`; it must `return` a JSON-able value."""
    script = (
        f"const tv = require({json.dumps(str(TIMEVIEW))});\n"
        f"const result = (() => {{ {body} }})();\n"
        "process.stdout.write(JSON.stringify(result));"
    )
    out = subprocess.run(
        [NODE, "-e", script],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "TZ": tz},
        timeout=30,
    )
    return json.loads(out.stdout)


def test_yesterday_is_a_local_calendar_day_even_across_dst():
    # US daylight saving started 2026-03-08, so that day had only 23 hours.
    r = run_js("""
        const now = new Date(2026, 2, 9, 12, 0).getTime();   // 9 Mar, noon local
        const w = tv.timeWindow("yesterday", now);
        return { hours: (w.to - w.from) / 3600,
                 from: new Date(w.from * 1000).toString(),
                 to: new Date(w.to * 1000).toString() };
    """)
    assert r["hours"] == 23
    assert r["from"].startswith("Sun Mar 08 2026 00:00:00")
    assert r["to"].startswith("Mon Mar 09 2026 00:00:00")


def test_session_worked_on_yesterday_and_today_counts_for_both():
    r = run_js("""
        const now = new Date(2026, 5, 10, 15, 0).getTime();
        const at = (d, h) => new Date(2026, 5, d, h).getTime() / 1000;
        const s = { status: "closed", last_activity: at(10, 9),
                    activity: [[at(9, 14), at(9, 16)], [at(10, 8), at(10, 9)]] };
        const old = { status: "closed", last_activity: at(1, 9), activity: [[at(1, 8), at(1, 9)]] };
        const check = (r, x) => tv.inRange(x, r, now, new Set());
        return { today: check("today", s), yesterday: check("yesterday", s), week: check("week", s),
                 oldWeek: check("week", old), oldAll: check("all", old) };
    """)
    assert r == {"today": True, "yesterday": True, "week": True, "oldWeek": False, "oldAll": True}


def test_falls_back_to_last_activity_without_spans():
    r = run_js("""
        const now = new Date(2026, 5, 10, 15, 0).getTime();
        const yesterdayNoon = new Date(2026, 5, 9, 12).getTime() / 1000;
        return [tv.inRange({ last_activity: yesterdayNoon }, "yesterday", now, new Set()),
                tv.inRange({}, "today", now, new Set())];
    """)
    assert r == [True, False]


def test_quiet_projects_need_old_activity_and_no_open_session():
    r = run_js("""
        const now = new Date(2026, 5, 30).getTime();
        const daysAgo = (n) => now / 1000 - n * 86400;
        const sessions = [
            { project_path: "/old", status: "closed", last_activity: daysAgo(40) },
            { project_path: "/old", status: "closed", last_activity: daysAgo(20) },
            { project_path: "/recent", status: "closed", last_activity: daysAgo(3) },
            { project_path: "/mixed", status: "closed", last_activity: daysAgo(30) },
            { project_path: "/mixed", status: "closed", last_activity: daysAgo(2) },
            { project_path: "/open-but-old", status: "idle", last_activity: daysAgo(30) },
        ];
        return [...tv.quietProjects(sessions, now)];
    """)
    assert r == ["/old"]


def test_resume_all_takes_newest_closed_sessions_up_to_the_limit():
    r = run_js("""
        const sessions = Array.from({ length: 9 }, (_, i) =>
            ({ session_id: "s" + i, status: "closed", last_activity: i }));
        sessions.push({ session_id: "open", status: "idle", last_activity: 100 });
        const plan = tv.resumeAllPlan(sessions);
        return { ids: plan.open.map((s) => s.session_id), skipped: plan.skipped,
                 limit: tv.RESUME_ALL_LIMIT };
    """)
    assert r == {"ids": ["s8", "s7", "s6", "s5", "s4", "s3"], "skipped": 3, "limit": 6}
