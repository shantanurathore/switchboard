"""Tests for static/costview.js (cost and token display), run in Node.

Skipped when Node isn't installed: it's only needed to test this browser code.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

COSTVIEW = Path(__file__).parents[1] / "switchboard" / "static" / "costview.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")


def run_js(body: str):
    """Run `body` with costview.js loaded as `cv`; it must `return` a JSON-able value."""
    script = (
        f"const cv = require({json.dumps(str(COSTVIEW))});\n"
        f"const result = (() => {{ {body} }})();\n"
        "process.stdout.write(JSON.stringify(result));"
    )
    out = subprocess.run(
        [NODE, "-e", script], capture_output=True, text=True, check=True, timeout=30
    )
    return json.loads(out.stdout)


def test_formats_costs_and_tokens():
    assert run_js(
        "return [0.004, 0, 3.456, 1234.5].map(cv.fmtCost)"
        ".concat([0, 950, 1234, 265519, 28658591, 2.5e9].map(cv.fmtTokens))"
    ) == ["<$0.01", "$0.00", "$3.46", "$1,235", "0", "950", "1.2K", "266K", "29M", "2.5B"]


def test_sum_marks_partial_when_some_sessions_have_no_price():
    result = run_js(
        "return cv.sumUsage(["
        "  {cost_usd: 1.5, tokens: {input: 10, output: 5}},"
        "  {cost_usd: null, tokens: {input: 100}},"
        "  {cost_usd: null, tokens: {}},"
        "])"
    )
    assert result == {"cost": 1.5, "partial": True, "tokens": 115}
    assert run_js("return cv.sumUsage([{cost_usd: null, tokens: {}}])") == {
        "cost": None,
        "partial": False,
        "tokens": 0,
    }
    assert run_js("return [cv.costText(null, true), cv.costText(2, true)]") == ["", "$2.00+"]


def test_latest_limits_uses_newest_snapshot_and_drops_reset_windows():
    result = run_js(
        "const w = (p, m, r) => ({used_percent: p, window_minutes: m, resets_at: r});"
        "return cv.latestLimits(["
        "  {limits: {at: 1, primary: w(90, 300, 5000), secondary: w(50, 10080, 5000)}},"
        "  {limits: {at: 2, primary: w(10, 300, 1000), secondary: w(4, 10080, 5000)}},"
        "  {limits: null},"
        "], 2000 * 1000)"
    )
    assert result == [{"label": "week", "percent": 4, "resetsAt": 5000}]
    labels = run_js("return [300, 10080, 1440, 45].map(cv.windowLabel)")
    assert labels == ["5h", "week", "1d", "45m"]
