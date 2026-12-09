"""Token counts and API-equivalent cost estimates.

Neither tool writes a dollar figure to disk, only token counts. The cost shown in the
dashboard is tokens times the public API price: an *estimate* of what the same work would
cost on the API. On a Claude or ChatGPT subscription you don't pay this amount.

Prices are US dollars per million tokens, standard tier, from Anthropic's and OpenAI's
published API pricing (both checked 2026-12-09; OpenAI's from
developers.openai.com/api/docs/pricing). Models not in a table get no cost, only tokens.
**Bump `PRICING_VERSION` whenever a table changes**, so cached transcripts are re-costed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

PRICING_VERSION = "2026-12-09b"


@dataclass(frozen=True)
class Price:
    input: float
    output: float
    cache_read: float
    # Over N prompt tokens in one request: (N, input-side multiplier, output multiplier).
    long_context: tuple[int, float, float] | None = None

    # Claude cache writes: 1.25x input for the 5-minute cache, 2x for the 1-hour cache.
    @property
    def cache_write_5m(self) -> float:
        return self.input * 1.25

    @property
    def cache_write_1h(self) -> float:
        return self.input * 2


# Matched by prefix, longest first, so dated ids (claude-haiku-4-5-20251001) match too.
CLAUDE_PRICES: dict[str, Price] = {
    "claude-fable-5-2": Price(8, 40, 0.20),
    "claude-mythos-5-2": Price(8, 40, 0.20),
    "claude-fable-5-1": Price(10, 50, 0.25),
    "claude-mythos-5-1": Price(10, 50, 0.25),
    "claude-fable-5": Price(10, 50, 1.00),
    "claude-mythos-5": Price(10, 50, 1.00),
    "claude-opus-5-5": Price(4, 20, 0.20),
    "claude-opus-5": Price(5, 25, 0.50),
    "claude-opus-4-8": Price(5, 25, 0.50),
    "claude-opus-4-7": Price(5, 25, 0.50),
    "claude-opus-4-6": Price(5, 25, 0.50),
    "claude-opus-4-5": Price(5, 25, 0.50),
    "claude-sonnet-5-5": Price(2, 10, 0.10),
    "claude-sonnet-5": Price(2, 10, 0.20),
    "claude-sonnet-4": Price(3, 15, 0.30),
    "claude-haiku-5-5": Price(0.10, 0.50, 0.01, long_context=(100_000, 5, 5)),
    "claude-haiku-4-5": Price(1, 5, 0.10),
}

# OpenAI (Codex). Cache writes aren't billed separately: they're plain input. Requests over
# 272K input tokens cost 2x on input and cached input, 1.5x on output (where listed).
_OPENAI_LONG = (272_000, 2, 1.5)
OPENAI_PRICES: dict[str, Price] = {
    "gpt-6.2-astra": Price(8, 40, 0.40, _OPENAI_LONG),
    "gpt-6.2-sol": Price(2, 10, 0.10, _OPENAI_LONG),
    "gpt-6.1-sol": Price(2, 10, 0.10, _OPENAI_LONG),
    "gpt-6.1-terra": Price(1, 5, 0.05, _OPENAI_LONG),
    "gpt-6-astra": Price(10, 50, 1.00, _OPENAI_LONG),
    "gpt-6-sol": Price(2, 10, 0.20, _OPENAI_LONG),
    "gpt-6-luna": Price(0.10, 0.50, 0.01, _OPENAI_LONG),
    "gpt-5.6-sol": Price(5, 30, 0.50, _OPENAI_LONG),
    "gpt-5.6-terra": Price(2, 12, 0.20, _OPENAI_LONG),
    "gpt-5.6-luna": Price(0.20, 1.20, 0.02, _OPENAI_LONG),
    "gpt-5.5": Price(5, 30, 0.50, _OPENAI_LONG),
    "gpt-5.4": Price(2.50, 15, 0.25, _OPENAI_LONG),
    "gpt-5.4-mini": Price(0.75, 4.50, 0.075),
    "gpt-5.4-nano": Price(0.20, 1.25, 0.02),
    "gpt-5.3-codex": Price(1.75, 14, 0.175),
    "gpt-5.2": Price(1.75, 14, 0.175),
    "gpt-5.1": Price(1.25, 10, 0.125),
    "gpt-5": Price(1.25, 10, 0.125),
    "gpt-5-mini": Price(0.25, 2, 0.025),
    "gpt-5-nano": Price(0.05, 0.40, 0.005),
}

_CLAUDE_PREFIXES = sorted(CLAUDE_PRICES, key=len, reverse=True)

TOKEN_KINDS = ("input", "output", "cache_write", "cache_read")


def claude_price(model: str | None) -> Price | None:
    if not model:
        return None
    return next((CLAUDE_PRICES[p] for p in _CLAUDE_PREFIXES if model.startswith(p)), None)


def openai_price(model: str | None) -> Price | None:
    """Exact id, or an id with a date suffix (gpt-5-2025-08-07). gpt-5 must not match gpt-5.4."""
    if not model:
        return None
    if model in OPENAI_PRICES:
        return OPENAI_PRICES[model]
    base, _, suffix = model.rpartition("-")
    while base and suffix.isdigit():  # strip -YYYY-MM-DD
        if base in OPENAI_PRICES:
            return OPENAI_PRICES[base]
        base, _, suffix = base.rpartition("-")
    return None


def _int(value: Any) -> int:
    return value if isinstance(value, int) and value > 0 else 0


class Usage:
    """Running token and cost totals for one session."""

    def __init__(self) -> None:
        self.tokens = dict.fromkeys(TOKEN_KINDS, 0)
        self.cost = 0.0
        self.unpriced = 0  # tokens from models with no known price

    def add_claude(self, model: str | None, usage: dict[str, Any]) -> None:
        """Add one Claude API response's `usage` block."""
        write = _int(usage.get("cache_creation_input_tokens"))
        split = usage.get("cache_creation") if isinstance(usage.get("cache_creation"), dict) else {}
        write_1h = min(_int(split.get("ephemeral_1h_input_tokens")), write)
        price = claude_price(model)
        self._charge(
            price,
            inp=_int(usage.get("input_tokens")),
            out=_int(usage.get("output_tokens")),
            read=_int(usage.get("cache_read_input_tokens")),
            writes=(
                (write - write_1h, price.cache_write_5m if price else 0.0),
                (write_1h, price.cache_write_1h if price else 0.0),
            ),
            fast=usage.get("speed") == "fast",
        )

    def add_openai(self, model: str | None, tokens: dict[str, int]) -> None:
        """Add one OpenAI request's tokens, given in TOKEN_KINDS form."""
        price = openai_price(model)
        self._charge(
            price,
            inp=_int(tokens.get("input")),
            out=_int(tokens.get("output")),
            read=_int(tokens.get("cache_read")),
            writes=((_int(tokens.get("cache_write")), price.input if price else 0.0),),
        )

    def _charge(
        self,
        price: Price | None,
        *,
        inp: int,
        out: int,
        read: int,
        writes: tuple[tuple[int, float], ...],
        fast: bool = False,
    ) -> None:
        write = sum(n for n, _ in writes)
        for kind, n in zip(TOKEN_KINDS, (inp, out, write, read), strict=True):
            self.tokens[kind] += n
        if price is None:
            self.unpriced += inp + out + write + read
            return
        in_factor = out_factor = 1.0
        if price.long_context and inp + read + write > price.long_context[0]:
            _, in_factor, out_factor = price.long_context
        if fast:  # Claude fast mode: every rate doubles
            in_factor, out_factor = in_factor * 2, out_factor * 2
        input_side = inp * price.input + read * price.cache_read + sum(n * r for n, r in writes)
        self.cost += (input_side * in_factor + out * price.output * out_factor) / 1_000_000

    def add_unpriced(self, tokens: dict[str, int]) -> None:
        """Add token counts that have no price."""
        for kind in TOKEN_KINDS:
            n = _int(tokens.get(kind))
            self.tokens[kind] += n
            self.unpriced += n

    def merge(self, other: dict[str, Any]) -> None:
        """Add a summary produced by `as_dict` (e.g. a subagent transcript)."""
        for kind in TOKEN_KINDS:
            self.tokens[kind] += _int((other.get("tokens") or {}).get(kind))
        self.cost += other.get("cost") or 0.0
        self.unpriced += _int(other.get("unpriced"))

    def as_dict(self) -> dict[str, Any]:
        return {"tokens": dict(self.tokens), "cost": self.cost, "unpriced": self.unpriced}
