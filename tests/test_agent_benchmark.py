# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""M4-5 agent benchmark: prompt set, MCP loop, cost report, manual-only workflow."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import pytest
import yaml
from conftest import REPO_ROOT

from siliconsmith.eval.cost import Usage, cost_usd, lookup_price
from siliconsmith.eval.loop import run_design_loop
from siliconsmith.eval.models import (
    Message,
    ToolCall,
    anthropic_headers,
    openai_headers,
    parse_anthropic_response,
    parse_openai_response,
)
from siliconsmith.eval.prompts import Prompt, load_prompts
from siliconsmith.eval.report import DesignResult, summarize
from siliconsmith.eval.tools import mcp_tools_to_anthropic, mcp_tools_to_openai
from siliconsmith.server import INSTRUCTIONS

WORKFLOW = REPO_ROOT / ".github" / "workflows" / "agent-benchmark.yml"
SCRIPT = REPO_ROOT / "scripts" / "run_agent_benchmark.py"
# Split so reuse lint does not read the assertion as a second SPDX identifier.
AGPL_TAG = "SPDX-License-" + "Identifier: AGPL-3.0-or-later"


def test_prompt_set_has_about_ten_designs_with_attribution() -> None:
    prompts = load_prompts()
    assert 8 <= len(prompts) <= 12
    ids = [p.id for p in prompts]
    assert len(ids) == len(set(ids))
    for prompt in prompts:
        assert prompt.id and prompt.title and prompt.project
        assert prompt.frontend == "verilog"
        assert "ui_in" in prompt.prompt and "uo_out" in prompt.prompt
        assert prompt.project in prompt.prompt
        assert "create_project" in prompt.prompt or "Siliconsmith" in prompt.prompt
    sources = {p.source.name.lower() for p in prompts}
    assert "verilogeval" in sources
    assert "rtllm" in sources
    attributed = [p for p in prompts if p.source.license == "MIT"]
    assert len(attributed) >= 4
    for prompt in attributed:
        assert prompt.source.url
        assert "MIT" in prompt.source.attribution


def test_each_prompt_file_carries_spdx_and_source_fields() -> None:
    prompts_dir = REPO_ROOT / "src" / "siliconsmith" / "eval" / "prompts"
    files = sorted(prompts_dir.glob("*.yaml"))
    assert 8 <= len(files) <= 12
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert "SPDX-FileCopyrightText: 2026 Adam Engelbrecht" in text
        assert AGPL_TAG in text
        data = yaml.safe_load(text)
        assert data["id"] == path.stem
        Prompt.from_mapping(data)


def test_workflow_is_manual_trigger_only() -> None:
    text = WORKFLOW.read_text()
    data = yaml.safe_load(text)
    assert data["name"] == "agent-benchmark"
    # PyYAML 1.1 treats the key `on:` as boolean True.
    assert "workflow_dispatch:" in text
    assert "schedule:" not in text
    assert "pull_request:" not in text
    on_block = data[True]
    assert set(on_block) == {"workflow_dispatch"}
    inputs = on_block["workflow_dispatch"]["inputs"]
    assert "model" in inputs and "provider" in inputs
    jobs = data["jobs"]
    assert "benchmark" in jobs
    job = jobs["benchmark"]
    assert job["runs-on"] == "ubuntu-24.04"
    runs = "\n".join(str(step.get("run", "")) for step in job["steps"])
    assert "run_agent_benchmark" in runs
    env_blob = json.dumps(job).lower()
    assert "openai_api_key" in env_blob or "anthropic_api_key" in env_blob
    assert "secrets." in text.lower()
    assert "push:" not in text.split("jobs:")[0]


def test_workflow_never_runs_on_push_or_pr_and_does_not_spend_by_default() -> None:
    text = WORKFLOW.read_text().lower()
    header = text.split("jobs:")[0]
    assert "push:" not in header
    assert "pull_request:" not in header
    assert "cron:" not in header
    assert "purchase" not in text
    assert "stripe" not in text


def test_lookup_price_and_cost_usd() -> None:
    inp, out = lookup_price("gpt-4.1")
    assert inp > 0 and out > 0
    usage = Usage(input_tokens=1_000_000, output_tokens=500_000)
    assert cost_usd(usage, "gpt-4.1") == pytest.approx(inp * 1 + out * 0.5)
    assert lookup_price("not-a-real-model-xyz") is None
    assert cost_usd(usage, "not-a-real-model-xyz") is None
    assert cost_usd(usage, "custom", input_price=1.0, output_price=2.0) == pytest.approx(2.0)


def test_summarize_reports_pass_rate_iterations_and_cost() -> None:
    designs = [
        DesignResult(
            id="a",
            title="A",
            passed=True,
            iterations=2,
            tool_calls=6,
            usage=Usage(1000, 200),
            cost_usd=0.01,
            stop_reason="passed",
        ),
        DesignResult(
            id="b",
            title="B",
            passed=False,
            iterations=8,
            tool_calls=20,
            usage=Usage(4000, 800),
            cost_usd=0.04,
            stop_reason="max_iterations",
        ),
    ]
    report = summarize(designs, model="gpt-4.1", provider="openai")
    assert report.passed == 1 and report.total == 2
    assert report.pass_rate == 0.5
    assert report.totals.iterations == 10
    assert report.totals.usage == Usage(5000, 1000)
    assert report.totals.cost_usd == pytest.approx(0.05)
    payload = report.to_dict()
    assert payload["pass_rate"] == 0.5
    assert payload["designs"][0]["iterations"] == 2
    assert payload["designs"][0]["input_tokens"] == 1000
    assert payload["designs"][0]["cost_usd"] == 0.01
    text = report.summary_text()
    assert "pass rate" in text.lower()
    assert "1/2" in text or "50" in text
    assert "iterations" in text.lower()
    assert "cost" in text.lower()


@dataclass
class FakeTool:
    name: str
    description: str = "a tool"
    input_schema: dict[str, Any] = field(
        default_factory=lambda: {"type": "object", "properties": {}}
    )


@dataclass
class FakeText:
    text: str


@dataclass
class FakeCallResult:
    is_error: bool = False
    structured_content: dict[str, Any] | None = None
    content: list[FakeText] = field(default_factory=list)


class FakeMcp:
    def __init__(self, outcomes: dict[str, FakeCallResult] | None = None) -> None:
        self.outcomes = outcomes or {}
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.tools = [
            FakeTool("create_project", "Create a project", {"type": "object", "properties": {}}),
            FakeTool("run_tests", "Simulate", {"type": "object", "properties": {}}),
            FakeTool("write_rtl", "Write RTL", {"type": "object", "properties": {}}),
        ]

    async def list_tools(self) -> Any:
        return type("Listed", (), {"tools": self.tools})()

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> FakeCallResult:
        args = arguments or {}
        self.calls.append((name, args))
        if name in self.outcomes:
            return self.outcomes[name]
        if name == "run_tests":
            return FakeCallResult(structured_content={"ok": True, "summary": "pass"})
        return FakeCallResult(structured_content={"ok": True, "summary": name})


class ScriptedModel:
    def __init__(self, replies: list[tuple[Message, Usage]]) -> None:
        self.replies = list(replies)
        self.seen: list[list[Message]] = []

    def complete(
        self, messages: list[Message], tools: list[dict[str, Any]]
    ) -> tuple[Message, Usage]:
        self.seen.append(list(messages))
        assert tools
        if not self.replies:
            return Message(role="assistant", content="done"), Usage(1, 1)
        return self.replies.pop(0)


def _call(tool: str, **arguments: Any) -> ToolCall:
    return ToolCall(id=f"call_{tool}", name=tool, arguments=arguments)


@pytest.mark.anyio
async def test_loop_passes_when_run_tests_returns_ok() -> None:
    model = ScriptedModel(
        [
            (
                Message(
                    role="assistant",
                    content="",
                    tool_calls=(_call("create_project", name="adder8"),),
                ),
                Usage(10, 4),
            ),
            (
                Message(
                    role="assistant",
                    content="",
                    tool_calls=(_call("run_tests", project="adder8", simulator="icarus"),),
                ),
                Usage(20, 6),
            ),
        ]
    )
    mcp = FakeMcp()
    prompt = Prompt(
        id="adder8",
        title="8-bit adder",
        project="adder8",
        frontend="verilog",
        prompt="Design adder8.",
        source=load_prompts()[0].source,
    )
    result = await run_design_loop(prompt, model=model, mcp=mcp, max_iterations=8)
    assert result.passed
    assert result.iterations == 2
    assert result.tool_calls == 2
    assert result.usage == Usage(30, 10)
    assert result.stop_reason == "passed"
    assert [name for name, _ in mcp.calls] == ["create_project", "run_tests"]
    assert (
        INSTRUCTIONS.split()[0] in model.seen[0][0].content
        or "Siliconsmith" in model.seen[0][0].content
    )


@pytest.mark.anyio
async def test_loop_fails_after_max_iterations_without_a_passing_sim() -> None:
    replies = [
        (
            Message(role="assistant", content="", tool_calls=(_call("write_rtl", path="src/x.v"),)),
            Usage(5, 2),
        )
        for _ in range(3)
    ]
    model = ScriptedModel(replies)
    mcp = FakeMcp(
        {
            "write_rtl": FakeCallResult(structured_content={"ok": True, "summary": "wrote"}),
            "run_tests": FakeCallResult(structured_content={"ok": False, "summary": "fail"}),
        }
    )
    prompt = Prompt(
        id="x",
        title="X",
        project="x",
        frontend="verilog",
        prompt="Do x.",
        source=load_prompts()[0].source,
    )
    result = await run_design_loop(prompt, model=model, mcp=mcp, max_iterations=3)
    assert not result.passed
    assert result.iterations == 3
    assert result.stop_reason == "max_iterations"


@pytest.mark.anyio
async def test_loop_stops_when_the_model_returns_no_tool_calls() -> None:
    model = ScriptedModel([(Message(role="assistant", content="I give up"), Usage(3, 2))])
    prompt = Prompt(
        id="x",
        title="X",
        project="x",
        frontend="verilog",
        prompt="Do x.",
        source=load_prompts()[0].source,
    )
    result = await run_design_loop(prompt, model=model, mcp=FakeMcp(), max_iterations=8)
    assert not result.passed
    assert result.iterations == 1
    assert result.stop_reason == "no_tool_calls"


@pytest.mark.anyio
async def test_loop_feeds_tool_errors_back_and_does_not_count_them_as_a_pass() -> None:
    model = ScriptedModel(
        [
            (
                Message(
                    role="assistant",
                    content="",
                    tool_calls=(_call("run_tests", project="missing"),),
                ),
                Usage(4, 1),
            ),
            (Message(role="assistant", content="cannot"), Usage(4, 1)),
        ]
    )
    mcp = FakeMcp(
        {
            "run_tests": FakeCallResult(
                is_error=True,
                content=[FakeText("project 'missing' not found")],
            )
        }
    )
    prompt = Prompt(
        id="x",
        title="X",
        project="x",
        frontend="verilog",
        prompt="Do x.",
        source=load_prompts()[0].source,
    )
    result = await run_design_loop(prompt, model=model, mcp=mcp, max_iterations=8)
    assert not result.passed
    tool_msg = model.seen[1][-1]
    assert tool_msg.role == "tool"
    assert "missing" in tool_msg.content


def test_openai_and_anthropic_tool_schemas_use_mcp_names() -> None:
    tools = [
        FakeTool(
            "create_project",
            "Create a project",
            {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
        )
    ]
    oai = mcp_tools_to_openai(tools)
    assert oai[0]["type"] == "function"
    assert oai[0]["function"]["name"] == "create_project"
    assert "name" in oai[0]["function"]["parameters"]["properties"]
    anth = mcp_tools_to_anthropic(tools)
    assert anth[0]["name"] == "create_project"
    assert anth[0]["input_schema"]["properties"]["name"]["type"] == "string"


def test_parse_openai_and_anthropic_responses() -> None:
    oai = parse_openai_response(
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": "create_project",
                                    "arguments": '{"name": "adder8"}',
                                },
                            }
                        ],
                    }
                }
            ],
            "usage": {"prompt_tokens": 11, "completion_tokens": 7},
        }
    )
    message, usage = oai
    assert message.tool_calls[0].name == "create_project"
    assert message.tool_calls[0].arguments == {"name": "adder8"}
    assert usage == Usage(11, 7)
    anth = parse_anthropic_response(
        {
            "content": [
                {"type": "text", "text": "working"},
                {
                    "type": "tool_use",
                    "id": "toolu_1",
                    "name": "run_tests",
                    "input": {"project": "adder8", "simulator": "icarus"},
                },
            ],
            "usage": {"input_tokens": 9, "output_tokens": 3},
        }
    )
    message, usage = anth
    assert "working" in (message.content or "")
    assert message.tool_calls[0].arguments["simulator"] == "icarus"
    assert usage == Usage(9, 3)


def test_auth_headers_do_not_embed_the_key_in_url() -> None:
    oai = openai_headers("sk-secret-value")
    assert oai["Authorization"] == "Bearer sk-secret-value"
    anth = anthropic_headers("sk-ant-secret")
    assert anth["x-api-key"] == "sk-ant-secret"
    dumped = json.dumps({"openai": oai, "anthropic": anth})
    # The helpers themselves hold the key; callers must not log the dict. The URL builders
    # take no key so a printed request line cannot leak it.
    from siliconsmith.eval.models import ANTHROPIC_URL, OPENAI_URL

    assert "sk-" not in OPENAI_URL
    assert "sk-" not in ANTHROPIC_URL
    assert "secret" in dumped  # the header dict is the secret channel, not the URL


def test_script_list_and_missing_key(
    load_script: Any, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    mod = load_script("run_agent_benchmark")
    assert mod.main(["--list"]) == 0
    out = capsys.readouterr().out
    for prompt in load_prompts():
        assert prompt.id in out
    assert mod.main(["--model", "gpt-4.1", "--provider", "openai"]) == 2
    err = capsys.readouterr().err
    assert "OPENAI_API_KEY" in err
    assert mod.main(["--model", "claude-sonnet-4-5", "--provider", "anthropic"]) == 2
    err = capsys.readouterr().err
    assert "ANTHROPIC_API_KEY" in err


def test_script_exists_and_is_agpl() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert AGPL_TAG in text
    assert "workflow_dispatch" in WORKFLOW.read_text()
