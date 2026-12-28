# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Token usage and a small table of approximate USD prices per million tokens."""

from __future__ import annotations

from dataclasses import dataclass

# USD per million tokens. Approximate public list prices; override on the command line.
# Unknown models report tokens and leave cost unset.
PRICES: dict[str, tuple[float, float]] = {
    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1-nano": (0.10, 0.40),
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "o4-mini": (1.10, 4.40),
    "o3": (2.00, 8.00),
    "claude-opus-4-5": (15.00, 75.00),
    "claude-sonnet-4-5": (3.00, 15.00),
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-3-5-sonnet": (3.00, 15.00),
    "claude-3-5-haiku": (0.80, 4.00),
}


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            self.input_tokens + other.input_tokens, self.output_tokens + other.output_tokens
        )


def lookup_price(model: str) -> tuple[float, float] | None:
    """`(input, output)` USD per million tokens, or None when the model is not in the table."""
    if model in PRICES:
        return PRICES[model]
    matches = [(name, price) for name, price in PRICES.items() if model.startswith(name)]
    if not matches:
        return None
    matches.sort(key=lambda item: len(item[0]), reverse=True)
    return matches[0][1]


def cost_usd(
    usage: Usage,
    model: str,
    *,
    input_price: float | None = None,
    output_price: float | None = None,
) -> float | None:
    """USD for `usage`. None when the model is unknown and no override prices were given."""
    if input_price is not None and output_price is not None:
        prices = (input_price, output_price)
    else:
        found = lookup_price(model)
        if found is None:
            return None
        prices = found
    return (usage.input_tokens * prices[0] + usage.output_tokens * prices[1]) / 1_000_000
