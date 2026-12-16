# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""check_mutation against the real toolchain image, through the real MCP tools (M4-6)."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import REPO_ROOT
from mcp import Client

from integration.test_emit import call, make_project
from integration.test_sim import counter_project
from siliconsmith.runners.docker import DockerRunner
from siliconsmith.server import build_server

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

FIXTURES = REPO_ROOT / "tests" / "fixtures" / "mutate"


@pytest.fixture
def server(tmp_path: Path, runner: DockerRunner, image: str) -> Client:
    return Client(build_server(tmp_path, None, runner=runner, image=image))


async def write_tests(client: Client, rel: str) -> None:
    wrote = await call(
        client,
        "write_test",
        project="counter",
        path="test/test.py",
        content=(FIXTURES / rel).read_text(),
    )
    assert wrote["ok"] is True, wrote["summary"]


# -- acceptance: strong tests pass; a test that asserts True is weak ----------------


async def test_strong_tests_on_the_counter_look_strong(server: Client, tmp_path: Path) -> None:
    async with server as client:
        await counter_project(client, tmp_path, "verilog")
        await write_tests(client, "test_strong.py")
        result = await call(
            client, "check_mutation", project="counter", simulator="icarus", count=8, seed=1
        )
        assert result["ok"] is True, result["summary"]
        details = result["details"]
        assert details["verdict"] == "strong"
        assert details["scored"] >= 4
        assert details["kill_rate"] >= 0.70
        status = await call(client, "status", project="counter")
        states = {s["key"]: s["state"] for s in status["details"]["steps"]}
        assert states["mutation"] == "pass"
        assert states["check"] == "pass"


async def test_a_test_that_asserts_true_looks_weak(server: Client, tmp_path: Path) -> None:
    async with server as client:
        await counter_project(client, tmp_path, "verilog")
        await write_tests(client, "test_weak.py")
        result = await call(
            client, "check_mutation", project="counter", simulator="icarus", count=8, seed=1
        )
        assert result["ok"] is False, result["summary"]
        details = result["details"]
        assert details["verdict"] == "weak"
        assert details["survived"] >= details["killed"]
        assert result["summary"].splitlines()[0].startswith("The tests look weak:")
        status = await call(client, "status", project="counter")
        states = {s["key"]: s["state"] for s in status["details"]["steps"]}
        assert states["mutation"] == "fail"


async def test_failing_original_tests_stop_before_faults(server: Client, tmp_path: Path) -> None:
    async with server as client:
        await make_project(client, tmp_path, "verilog")
        # The starter tests from create_project do not match a blank/starter design in a way
        # that is guaranteed to fail; write a test that always fails instead.
        wrote = await call(
            client,
            "write_test",
            project="counter",
            path="test/test.py",
            content=(
                # REUSE-IgnoreStart
                "# SPDX-FileCopyrightText: 2026 Adam Engelbrecht\n"
                "# SPDX-License-Identifier: AGPL-3.0-or-later\n"
                # REUSE-IgnoreEnd
                "import cocotb\n\n"
                "@cocotb.test()\n"
                "async def test_always_fails(dut):\n"
                '    """Covers: R1"""\n'
                "    assert False\n"
            ),
        )
        assert wrote["ok"] is True, wrote["summary"]
        result = await call(client, "check_mutation", project="counter", count=8)
        assert result["ok"] is False
        assert result["details"]["verdict"] == "baseline_failed"
        assert "original tests must pass" in result["summary"]
