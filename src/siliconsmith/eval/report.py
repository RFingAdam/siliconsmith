# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Per-design and whole-run reports: pass rate, iterations, tokens, cost."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconsmith.eval.cost import Usage


@dataclass
class DesignResult:
    id: str
    title: str
    passed: bool
    iterations: int
    tool_calls: int
    usage: Usage
    cost_usd: float | None
    stop_reason: str


@dataclass(frozen=True)
class Totals:
    iterations: int
    usage: Usage
    cost_usd: float | None


@dataclass
class BenchmarkReport:
    model: str
    provider: str
    passed: int
    total: int
    pass_rate: float
    designs: list[DesignResult]
    totals: Totals

    def to_dict(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "provider": self.provider,
            "passed": self.passed,
            "total": self.total,
            "pass_rate": self.pass_rate,
            "designs": [
                {
                    "id": item.id,
                    "title": item.title,
                    "passed": item.passed,
                    "iterations": item.iterations,
                    "tool_calls": item.tool_calls,
                    "input_tokens": item.usage.input_tokens,
                    "output_tokens": item.usage.output_tokens,
                    "cost_usd": item.cost_usd,
                    "stop_reason": item.stop_reason,
                }
                for item in self.designs
            ],
            "totals": {
                "iterations": self.totals.iterations,
                "input_tokens": self.totals.usage.input_tokens,
                "output_tokens": self.totals.usage.output_tokens,
                "cost_usd": self.totals.cost_usd,
            },
        }

    def summary_text(self) -> str:
        rate = f"{self.pass_rate:.0%}" if self.total else "n/a"
        cost = "unknown" if self.totals.cost_usd is None else f"${self.totals.cost_usd:.4f}"
        lines = [
            f"pass rate {self.passed}/{self.total} ({rate})",
            f"iterations {self.totals.iterations} (sum of MCP loop turns)",
            (f"tokens {self.totals.usage.input_tokens} in / {self.totals.usage.output_tokens} out"),
            f"cost {cost} (approximate; see price table or --input-price/--output-price)",
        ]
        for item in self.designs:
            mark = "PASS" if item.passed else "FAIL"
            item_cost = "n/a" if item.cost_usd is None else f"${item.cost_usd:.4f}"
            lines.append(
                f"  {item.id}: {mark}  iterations={item.iterations}  "
                f"tokens={item.usage.input_tokens}+{item.usage.output_tokens}  "
                f"cost={item_cost}  {item.stop_reason}"
            )
        return "\n".join(lines)


def summarize(designs: list[DesignResult], *, model: str, provider: str) -> BenchmarkReport:
    passed = sum(1 for item in designs if item.passed)
    total = len(designs)
    usage = Usage(0, 0)
    iterations = 0
    costs: list[float] = []
    known = True
    for item in designs:
        usage = usage + item.usage
        iterations += item.iterations
        if item.cost_usd is None:
            known = False
        else:
            costs.append(item.cost_usd)
    return BenchmarkReport(
        model=model,
        provider=provider,
        passed=passed,
        total=total,
        pass_rate=(passed / total) if total else 0.0,
        designs=list(designs),
        totals=Totals(
            iterations=iterations,
            usage=usage,
            cost_usd=None if not known else sum(costs),
        ),
    )
