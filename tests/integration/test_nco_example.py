# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""NCO/PWM example through the MCP tools: cocotb period and spectrum, then synthesis at 1x1."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import REPO_ROOT
from mcp import Client

from integration.test_emit import call
from siliconsmith.runners.docker import DockerRunner
from siliconsmith.server import build_server

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

EXAMPLE = REPO_ROOT / "examples" / "nco"
NCO_TESTS = {
    "test_frequency_word_slow_period_and_spectrum",
    "test_frequency_word_fast_period_and_spectrum",
    "test_pwm_duty_cycle",
}


@pytest.fixture
def server(tmp_path: Path, runner: DockerRunner, image: str) -> Client:
    return Client(build_server(tmp_path, None, runner=runner, image=image))


async def nco_project(client: Client, root: Path) -> Path:
    await call(
        client,
        "create_project",
        name="nco",
        frontend="verilog",
        author="Ada Lovelace",
        description="A 12-bit DDS sine and an 8-bit PWM.",
    )
    wrote_rtl = await call(
        client,
        "write_rtl",
        project="nco",
        path="src/nco.v",
        content=(EXAMPLE / "src" / "nco.v").read_text(),
    )
    assert wrote_rtl["ok"] is True, wrote_rtl["summary"]
    spec = await call(
        client, "write_spec", project="nco", content=(EXAMPLE / "spec.yaml").read_text()
    )
    assert spec["ok"] is True, spec["summary"]
    wrote_test = await call(
        client,
        "write_test",
        project="nco",
        path="test/test.py",
        content=(EXAMPLE / "test" / "test.py").read_text(),
    )
    assert wrote_test["ok"] is True, wrote_test["summary"]
    assert wrote_test["details"]["wait_warnings"] == []
    return root / "nco"


@pytest.mark.parametrize("sim", ("icarus", "verilator"))
async def test_nco_sim(server: Client, tmp_path: Path, sim: str) -> None:
    async with server as client:
        await nco_project(client, tmp_path)
        result = await call(client, "run_tests", project="nco", simulator=sim)
        assert result["ok"] is True, result["summary"]
        tests = {t["name"]: t for t in result["details"]["tests"]}
        assert set(tests) == NCO_TESTS
        assert {t["outcome"] for t in tests.values()} == {"pass"}
        assert result["details"]["coverage"] == {
            "covered": ["R1", "R2", "R3"],
            "uncovered": [],
            "unknown": [],
        }


async def test_nco_synthesizes_at_tt_1x1(server: Client, tmp_path: Path) -> None:
    async with server as client:
        await nco_project(client, tmp_path)
        result = await call(client, "synthesize", project="nco")
        assert result["ok"] is True, result["summary"]
        util = result["details"]["utilization"]
        assert util["tiles"] == "1x1"
        assert util["verdict"] in {"ok", "warn"}
        assert util["estimate"] < 1.0, f"NCO does not fit a 1x1 tile: {util}"
