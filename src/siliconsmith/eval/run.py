# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""CLI for the agent benchmark: list prompts or run them through the MCP loop."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from mcp import Client

from siliconsmith.eval.cost import cost_usd
from siliconsmith.eval.loop import DEFAULT_MAX_ITERATIONS, run_design_loop
from siliconsmith.eval.models import AnthropicClient, Completer, ModelError, OpenAIClient
from siliconsmith.eval.prompts import Prompt, load_prompts
from siliconsmith.eval.report import BenchmarkReport, DesignResult, summarize
from siliconsmith.server import build_server

PROVIDERS = ("openai", "anthropic")
KEY_FOR = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="run_agent_benchmark",
        description=(
            "Run the Siliconsmith agent benchmark (about 10 prompts through the MCP loop). "
            "Needs a model API key. The GitHub workflow is workflow_dispatch only, so a PR "
            "cannot spend that key."
        ),
    )
    parser.add_argument("--list", action="store_true", help="print prompt ids and exit")
    parser.add_argument("--model", help="model id, for example gpt-4.1 or claude-sonnet-4-5")
    parser.add_argument("--provider", choices=PROVIDERS, default="openai")
    parser.add_argument(
        "--api-key",
        help="API key (otherwise OPENAI_API_KEY or ANTHROPIC_API_KEY from the environment)",
    )
    parser.add_argument("--root", type=Path, help="directory that will hold project folders")
    parser.add_argument("--out", type=Path, help="write the JSON report here")
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=DEFAULT_MAX_ITERATIONS,
        help=f"MCP loop turns per design (default {DEFAULT_MAX_ITERATIONS})",
    )
    parser.add_argument("--only", help="run a single prompt id")
    parser.add_argument(
        "--input-price",
        type=float,
        help="USD per million input tokens (overrides the built-in table)",
    )
    parser.add_argument(
        "--output-price",
        type=float,
        help="USD per million output tokens (overrides the built-in table)",
    )
    return parser


def api_key_for(
    provider: str, explicit: str | None, env: Mapping[str, str] | None = None
) -> str | None:
    environ = os.environ if env is None else env
    raw = explicit if explicit is not None else environ.get(KEY_FOR[provider], "")
    key = (raw or "").strip()
    return key or None


def make_model(provider: str, model: str, api_key: str) -> Completer:
    if provider == "openai":
        return OpenAIClient(model, api_key)
    if provider == "anthropic":
        return AnthropicClient(model, api_key)
    raise ValueError(f"unknown provider {provider!r}")


def _with_cost(
    result: DesignResult,
    model: str,
    input_price: float | None,
    output_price: float | None,
) -> DesignResult:
    result.cost_usd = cost_usd(
        result.usage, model, input_price=input_price, output_price=output_price
    )
    return result


async def run_benchmark(
    prompts: Sequence[Prompt],
    *,
    model: Completer,
    mcp: Client,
    model_id: str,
    provider: str,
    max_iterations: int,
    input_price: float | None = None,
    output_price: float | None = None,
) -> BenchmarkReport:
    designs: list[DesignResult] = []
    for prompt in prompts:
        result = await run_design_loop(prompt, model=model, mcp=mcp, max_iterations=max_iterations)
        designs.append(_with_cost(result, model_id, input_price, output_price))
        mark = "PASS" if result.passed else "FAIL"
        print(
            f"{result.id}: {mark}  iterations={result.iterations}  stop={result.stop_reason}",
            flush=True,
        )
    return summarize(designs, model=model_id, provider=provider)


def _select(prompts: list[Prompt], only: str | None) -> list[Prompt]:
    if only is None:
        return prompts
    chosen = [item for item in prompts if item.id == only]
    if not chosen:
        known = ", ".join(item.id for item in prompts)
        raise ValueError(f"unknown prompt {only!r}; choose one of: {known}")
    return chosen


async def _run_with_server(
    prompts: list[Prompt],
    *,
    root: Path,
    model: Completer,
    model_id: str,
    provider: str,
    max_iterations: int,
    input_price: float | None,
    output_price: float | None,
) -> BenchmarkReport:
    root.mkdir(parents=True, exist_ok=True)
    async with Client(build_server(root, "verilog")) as client:
        return await run_benchmark(
            prompts,
            model=model,
            mcp=client,
            model_id=model_id,
            provider=provider,
            max_iterations=max_iterations,
            input_price=input_price,
            output_price=output_price,
        )


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        prompts = load_prompts()
    except ValueError as exc:
        print(f"siliconsmith: {exc}", file=sys.stderr)
        return 1
    if args.list:
        for item in prompts:
            print(f"{item.id}: {item.title} [{item.source.name}]")
        return 0
    if not args.model:
        print("siliconsmith: --model is required unless you pass --list", file=sys.stderr)
        return 2
    key = api_key_for(args.provider, args.api_key)
    if key is None:
        print(f"siliconsmith: set {KEY_FOR[args.provider]} or pass --api-key", file=sys.stderr)
        return 2
    try:
        chosen = _select(prompts, args.only)
    except ValueError as exc:
        print(f"siliconsmith: {exc}", file=sys.stderr)
        return 2
    root = args.root if args.root is not None else Path.cwd() / "build" / "agent-benchmark"
    client = make_model(args.provider, args.model, key)
    try:
        report = asyncio.run(
            _run_with_server(
                chosen,
                root=root,
                model=client,
                model_id=args.model,
                provider=args.provider,
                max_iterations=args.max_iterations,
                input_price=args.input_price,
                output_price=args.output_price,
            )
        )
    except ModelError as exc:
        print(f"siliconsmith: {exc}", file=sys.stderr)
        return 1
    print(report.summary_text())
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report.to_dict(), indent=2) + "\n", encoding="utf-8")
        print(f"wrote {args.out}")
    return 0
