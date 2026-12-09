// Pure helpers for token counts and API-equivalent cost estimates (no DOM).
// Loaded by the page before app.js; also required by tests/test_costview.py through Node.

const TOKEN_LABELS = {
  input: "input", output: "output", cache_write: "cache write", cache_read: "cache read",
};

function tokenTotal(tokens) {
  return Object.values(tokens || {}).reduce((a, n) => a + (n || 0), 0);
}

// Sum cost and tokens over sessions. `cost` is null when no session has a known price.
function sumUsage(sessions) {
  const total = { cost: null, partial: false, tokens: 0 };
  for (const s of sessions) {
    total.tokens += tokenTotal(s.tokens);
    if (s.cost_usd != null) total.cost = (total.cost || 0) + s.cost_usd;
    if (s.cost_partial || (s.cost_usd == null && tokenTotal(s.tokens) > 0)) total.partial = true;
  }
  return total;
}

function fmtCost(usd) {
  if (usd == null) return "";
  if (usd > 0 && usd < 0.01) return "<$0.01";
  if (usd < 100) return `$${usd.toFixed(2)}`;
  return `$${Math.round(usd).toLocaleString("en-US")}`;
}

function fmtTokens(n) {
  if (!n) return "0";
  if (n < 1000) return String(n);
  if (n < 1e6) return `${(n / 1e3).toFixed(n < 1e4 ? 1 : 0)}K`;
  if (n < 1e9) return `${(n / 1e6).toFixed(n < 1e7 ? 1 : 0)}M`;
  return `${(n / 1e9).toFixed(1)}B`;
}

// Text for a cost figure: "$1.23", "$1.23+" when some tokens have no price, "" when none do.
function costText(cost, partial) {
  if (cost == null) return "";
  return fmtCost(cost) + (partial ? "+" : "");
}

function usageTooltip(s) {
  const lines = Object.entries(TOKEN_LABELS)
    .filter(([k]) => s.tokens && s.tokens[k])
    .map(([k, label]) => `${label}: ${s.tokens[k].toLocaleString("en-US")}`);
  if (s.cost_usd == null) {
    lines.push("No API price known for this model, so no cost estimate.");
  } else {
    lines.push("Estimated at public API prices. On a subscription you don't pay this.");
    if (s.cost_partial) lines.push("Some tokens came from a model with no known price (not included).");
  }
  return lines.join("\n");
}

function windowLabel(minutes) {
  if (minutes === 10080) return "week";
  if (minutes && minutes % 1440 === 0) return `${minutes / 1440}d`;
  if (minutes && minutes % 60 === 0) return `${minutes / 60}h`;
  return minutes ? `${minutes}m` : "";
}

// Newest Codex plan-usage snapshot, keeping only windows that haven't reset since.
// Returns [{label, percent, resetsAt}] (maybe empty).
function latestLimits(sessions, nowMs) {
  let newest = null;
  for (const s of sessions) {
    if (s.limits && (!newest || s.limits.at > newest.at)) newest = s.limits;
  }
  if (!newest) return [];
  const out = [];
  for (const key of ["primary", "secondary"]) {
    const w = newest[key];
    if (!w || (w.resets_at && w.resets_at * 1000 <= nowMs)) continue;
    out.push({ label: windowLabel(w.window_minutes), percent: w.used_percent, resetsAt: w.resets_at });
  }
  return out;
}

if (typeof module !== "undefined") {
  module.exports = { tokenTotal, sumUsage, fmtCost, fmtTokens, costText, usageTooltip, latestLimits, windowLabel };
}
