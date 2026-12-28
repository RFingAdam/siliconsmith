# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Real KLayout CLI in the pinned LibreLane image (skipped if that image is not local)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from gds_bytes import PNG_MAGIC, write_minimal_gds
from mcp import Client

from siliconsmith.runners.docker import DockerRunner
from siliconsmith.scaffold import create_project
from siliconsmith.server import build_server
from siliconsmith.tools.render_layout import image_rel
from siliconsmith.tt_lock import librelane_image

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

COUNTER_RUN = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"


@pytest.fixture(scope="session")
def librelane_runner() -> DockerRunner:
    name = librelane_image()
    if shutil.which("docker") is None:
        pytest.skip("docker is not installed")
    proc = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Id}}", name],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        pytest.skip(
            f"LibreLane image {name} is not present locally; "
            f"run `docker pull {name}` (M2-1 caches it in CI)"
        )
    return DockerRunner(name)


async def test_klayout_in_librelane_writes_a_png(
    librelane_runner: DockerRunner, tmp_path: Path
) -> None:
    project, _ = create_project(tmp_path, "chip", "verilog", "Ada", "A chip.")
    write_minimal_gds(
        project.dir / "build" / ".ss" / COUNTER_RUN / "out" / "final" / "gds" / "tt_um_chip.gds"
    )
    server = build_server(tmp_path, "verilog", runner=librelane_runner)
    async with Client(server) as client:
        result = await client.call_tool(
            "render_layout", {"project": "chip", "run_id": COUNTER_RUN, "format": "png"}
        )
    assert not result.is_error, result.content
    data = result.structured_content
    assert data is not None
    assert data["ok"] is True
    image = image_rel(COUNTER_RUN, "png")
    assert data["details"]["image"] == image
    assert f"]({image})" in data["summary"]
    raw = (project.dir / image).read_bytes()
    assert raw.startswith(PNG_MAGIC)
    assert len(raw) > 32
