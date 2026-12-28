# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""CPU example through the MCP tools: cocotb Fibonacci on uo_out, then synthesis at 2x2."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import REPO_ROOT
from mcp import Client

from integration.test_emit import call
from siliconsmith.runners.docker import DockerRunner
from siliconsmith.server import build_server

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

EXAMPLE = REPO_ROOT / "examples" / "cpu"
CPU_TESTS = {
    "test_fibonacci_10_on_uo_out",
    "test_fibonacci_0",
    "test_fibonacci_1",
    "test_fibonacci_13_and_halt_stays",
}


@pytest.fixture
def server(tmp_path: Path, runner: DockerRunner, image: str) -> Client:
    return Client(build_server(tmp_path, None, runner=runner, image=image))


async def cpu_project(client: Client, root: Path) -> Path:
    await call(
        client,
        "create_project",
        name="cpu",
        frontend="verilog",
        author="Ada Lovelace",
        description="A tiny RV32E-subset CPU that runs Fibonacci.",
    )
    wrote_rtl = await call(
        client,
        "write_rtl",
        project="cpu",
        path="src/cpu.v",
        content=(EXAMPLE / "src" / "cpu.v").read_text(),
    )
    assert wrote_rtl["ok"] is True, wrote_rtl["summary"]
    spec = await call(
        client, "write_spec", project="cpu", content=(EXAMPLE / "spec.yaml").read_text()
    )
    assert spec["ok"] is True, spec["summary"]
    wrote_test = await call(
        client,
        "write_test",
        project="cpu",
        path="test/test.py",
        content=(EXAMPLE / "test" / "test.py").read_text(),
    )
    assert wrote_test["ok"] is True, wrote_test["summary"]
    assert wrote_test["details"]["wait_warnings"] == []
    return root / "cpu"


@pytest.mark.parametrize("sim", ("icarus", "verilator"))
async def test_cpu_sim(server: Client, tmp_path: Path, sim: str) -> None:
    async with server as client:
        await cpu_project(client, tmp_path)
        result = await call(client, "run_tests", project="cpu", simulator=sim)
        assert result["ok"] is True, result["summary"]
        tests = {t["name"]: t for t in result["details"]["tests"]}
        assert set(tests) == CPU_TESTS
        assert {t["outcome"] for t in tests.values()} == {"pass"}
        assert result["details"]["coverage"] == {
            "covered": ["R1", "R2", "R3"],
            "uncovered": [],
            "unknown": [],
        }


async def test_cpu_synthesizes_at_tt_2x2(server: Client, tmp_path: Path) -> None:
    async with server as client:
        await cpu_project(client, tmp_path)
        result = await call(client, "synthesize", project="cpu")
        assert result["ok"] is True, result["summary"]
        util = result["details"]["utilization"]
        assert util["tiles"] == "2x2"
        assert util["verdict"] in {"ok", "warn"}
        assert util["estimate"] < 1.0, f"CPU does not fit a 2x2 tile: {util}"
