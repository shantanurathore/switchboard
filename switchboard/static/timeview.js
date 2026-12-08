// Time shortcuts: which sessions fall in "Today", "Yesterday", "Last 7 days" or have "gone quiet".
// Pure functions (no DOM), so they can be tested outside the browser (tests/test_timeview.py).
// All day boundaries are the user's *local* midnight, computed with calendar arithmetic so
// daylight-saving days (23 or 25 hours) still line up.
"use strict";

const QUIET_DAYS = 14;
const RESUME_ALL_LIMIT = 6;

// Epoch seconds of local midnight, `offsetDays` days from the day containing `nowMs`.
function dayStart(nowMs, offsetDays = 0) {
  const d = new Date(nowMs);
  return new Date(d.getFullYear(), d.getMonth(), d.getDate() + offsetDays).getTime() / 1000;
}

// The [from, to) window (epoch seconds) for a range, or null for "any time" / "quiet".
function timeWindow(range, nowMs) {
  switch (range) {
    case "today":
      return { from: dayStart(nowMs, 0), to: Infinity };
    case "yesterday":
      return { from: dayStart(nowMs, -1), to: dayStart(nowMs, 0) };
    case "week":
      return { from: dayStart(nowMs, -6), to: Infinity }; // today plus the 6 days before
    default:
      return null;
  }
}

// Was the session worked on at any point inside the window?
function activeIn(session, win) {
  let spans = session.activity;
  if (!spans || !spans.length) {
    const t = session.last_activity ?? session.started_at;
    if (t == null) return false;
    spans = [[t, t]];
  }
  return spans.some(([start, end]) => start < win.to && end >= win.from);
}

// Project paths whose sessions are all closed and untouched for `days` days.
function quietProjects(sessions, nowMs, days = QUIET_DAYS) {
  const cutoff = nowMs / 1000 - days * 86400;
  const latest = new Map();
  const open = new Set();
  for (const s of sessions) {
    const key = s.project_path || "(unknown)";
    if (s.status !== "closed") open.add(key);
    latest.set(key, Math.max(latest.get(key) ?? 0, s.last_activity ?? 0));
  }
  const quiet = new Set();
  for (const [key, t] of latest) if (!open.has(key) && t < cutoff) quiet.add(key);
  return quiet;
}

// Does a session pass the time shortcut? `quiet` is the precomputed quietProjects() set.
function inRange(session, range, nowMs, quiet) {
  if (range === "quiet") return quiet.has(session.project_path || "(unknown)");
  const win = timeWindow(range, nowMs);
  return win === null || activeIn(session, win);
}

// The sessions "Resume all" would open: closed ones, most recent first, capped.
function resumeAllPlan(sessions, limit = RESUME_ALL_LIMIT) {
  const closed = sessions
    .filter((s) => s.status === "closed")
    .sort((a, b) => (b.last_activity ?? 0) - (a.last_activity ?? 0));
  return { open: closed.slice(0, limit), skipped: Math.max(closed.length - limit, 0) };
}

if (typeof module !== "undefined") {
  module.exports = { QUIET_DAYS, RESUME_ALL_LIMIT, dayStart, timeWindow, activeIn, quietProjects, inRange, resumeAllPlan };
}
