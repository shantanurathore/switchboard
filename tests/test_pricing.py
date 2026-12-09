"""Token counting and API-equivalent cost estimates."""

from __future__ import annotations

import pytest
from conftest import claude_msg, write_jsonl

from switchboard.models import usage_fields
from switchboard.pricing import Usage, claude_price, openai_price
from switchboard.sources import claude

M = 1_000_000


def test_price_lookup_by_prefix_handles_dated_ids_and_unknown_models():
    assert claude_price("claude-opus-5-5").input == 4
    assert claude_price("claude-opus-5").input == 5  # not shadowed by opus-5-5
    assert claude_price("claude-haiku-4-5-20251001").output == 5
    assert claude_price("gpt-6.2-sol") is None
    assert claude_price(None) is None


def test_openai_lookup_never_confuses_neighbouring_models():
    assert openai_price("gpt-6.2-sol").input == 2
    assert openai_price("gpt-5").input == 1.25
    assert openai_price("gpt-5.4").input == 2.50  # not gpt-5
    assert openai_price("gpt-5-2025-08-07").input == 1.25  # dated snapshot
    assert openai_price("gpt-5.5-pro") is None
    assert openai_price("gpt-6.2-sol-mini") is None


def test_openai_long_requests_cost_more():
    short, long = Usage(), Usage()
    short.add_openai("gpt-6.2-sol", {"input": 200_000, "output": 1_000})
    long.add_openai("gpt-6.2-sol", {"input": 300_000, "output": 1_000})
    assert short.cost == pytest.approx(0.4 + 0.01)
    assert long.cost == pytest.approx(0.6 * 2 + 0.01 * 1.5)


def test_cost_covers_every_token_kind_and_cache_ttl():
    u = Usage()
    u.add_claude(
        "claude-opus-5-5",
        {
            "input_tokens": M,
            "output_tokens": M,
            "cache_read_input_tokens": M,
            "cache_creation_input_tokens": 2 * M,
            "cache_creation": {"ephemeral_5m_input_tokens": M, "ephemeral_1h_input_tokens": M},
        },
    )
    # 4 input + 20 output + 0.20 read + 5 (5m write, 1.25x) + 8 (1h write, 2x)
    assert u.cost == pytest.approx(37.20)
    assert u.tokens == {"input": M, "output": M, "cache_write": 2 * M, "cache_read": M}


def test_fast_mode_and_long_prompt_tiers():
    fast = Usage()
    fast.add_claude("claude-opus-5-5", {"output_tokens": M, "speed": "fast"})
    assert fast.cost == pytest.approx(40)
    small, big = Usage(), Usage()
    small.add_claude("claude-haiku-5-5", {"input_tokens": 100_000})
    big.add_claude("claude-haiku-5-5", {"input_tokens": 200_000})
    assert small.cost == pytest.approx(0.01)
    assert big.cost == pytest.approx(0.10)  # whole request at the >100K rate


def test_unknown_models_count_tokens_but_not_cost():
    u = Usage()
    u.add_claude("claude-opus-5-5", {"output_tokens": M})
    u.add_unpriced({"input": 500, "output": 500})
    fields = usage_fields(u.as_dict())
    assert fields["cost_usd"] == pytest.approx(20)
    assert fields["cost_partial"] is True
    only_unknown = Usage()
    only_unknown.add_unpriced({"input": 10})
    assert usage_fields(only_unknown.as_dict())["cost_usd"] is None
    assert usage_fields(None) == {"tokens": {}, "cost_usd": None, "cost_partial": False}


def _reply(msg_id, ts, text, output_tokens, model="claude-opus-5-5"):
    entry = claude_msg("assistant", [{"type": "text", "text": text}], ts)
    entry["message"].update(id=msg_id, model=model, usage={"output_tokens": output_tokens})
    return entry


def test_claude_usage_counted_once_per_response_and_includes_subagents(tmp_path, cache):
    proj = tmp_path / ".claude" / "projects" / "-work-alpha"
    write_jsonl(
        proj / "s1.jsonl",
        [
            claude_msg("user", "Do it", "2026-01-01T10:00:00Z"),
            # One API response written as two entries (one per content block).
            _reply("msg_1", "2026-01-01T10:00:01Z", "part one", M),
            _reply("msg_1", "2026-01-01T10:00:01Z", "part two", M),
            _reply("msg_2", "2026-01-01T10:00:02Z", "done", M),
        ],
    )
    write_jsonl(
        proj / "s1" / "subagents" / "agent-1.jsonl",
        [_reply("msg_3", "2026-01-01T10:00:03Z", "sub", M, model="claude-haiku-4-5-20251001")],
    )
    [s] = claude.list_sessions(tmp_path / ".claude", cache)
    assert s.tokens["output"] == 3 * M
    assert s.cost_usd == pytest.approx(20 + 20 + 5)
    assert s.cost_partial is False
