# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Worker `render` verb: call the KLayout CLI as a subprocess, never import it."""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

import pytest
from gds_bytes import MINIMAL_PNG, PNG_MAGIC, write_minimal_gds

from siliconsmith.worker import render as render_mod
from siliconsmith.worker.render import klayout_command, run

STUB = r"""#!/usr/bin/env python3
import sys
from pathlib import Path
vals = {}
args = sys.argv[1:]
i = 0
while i < len(args):
    if args[i] == "-rd" and i + 1 < len(args):
        key, _, value = args[i + 1].partition("=")
        vals[key] = value
        i += 2
        continue
    i += 1
out = Path(vals["image_path"])
fmt = vals.get("image_format", "png").lower()
if fmt == "svg":
    out.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"/>\n')
else:
    out.write_bytes(
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f"
        b"\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
    )
out.with_suffix(out.suffix + ".argv").write_text("\0".join(sys.argv[1:]))
"""


def install_stub(tmp_path: Path) -> Path:
    binary = tmp_path / "bin" / "klayout"
    binary.parent.mkdir()
    binary.write_text(STUB)
    binary.chmod(binary.stat().st_mode | stat.S_IEXEC)
    return binary.parent


def work_tree(tmp_path: Path) -> tuple[Path, Path, Path]:
    """`/work/build` layout the worker sees, rooted at tmp_path/work."""
    work = tmp_path / "work"
    gds = write_minimal_gds(work / "build" / ".ss" / "run1" / "out" / "final" / "gds" / "top.gds")
    image = work / "build" / ".ss" / "run1" / "layout.png"
    return work, gds, image


def test_klayout_command_is_the_cli_not_an_import() -> None:
    argv = klayout_command(
        gds="/work/build/a.gds",
        image="/work/build/a.png",
        fmt="png",
        script="/work/build/scrot.py",
        width=2000,
        height=2000,
    )
    assert argv[0] == "klayout"
    assert "-b" in argv
    assert "-zz" in argv
    assert "-r" in argv
    assert argv[argv.index("-r") + 1] == "/work/build/scrot.py"
    joined = " ".join(argv)
    assert "import klayout" not in joined
    assert "-m klayout" not in joined
    assert "python -c" not in joined


def test_render_writes_png_via_klayout_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bindir = install_stub(tmp_path)
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setattr(render_mod, "WORK_ROOT", str(tmp_path / "work"))
    work, gds, image = work_tree(tmp_path)
    del work
    result = run(
        {
            "gds": "build/.ss/run1/out/final/gds/top.gds",
            "image": "build/.ss/run1/layout.png",
            "format": "png",
        }
    )
    assert result["state"] == "ok"
    assert result["format"] == "png"
    assert image.read_bytes().startswith(PNG_MAGIC)
    argv = image.with_suffix(".png.argv").read_text().split("\0")
    assert argv[0] in ("-b", "-zz")
    assert "-r" in argv
    script = Path(argv[argv.index("-r") + 1])
    assert script.is_file()
    text = script.read_text()
    assert "import pya" in text or "pya." in text
    assert "import klayout" not in text
    assert gds.is_file()
    assert result["bytes"] == len(MINIMAL_PNG)


def test_render_writes_svg_via_klayout_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bindir = install_stub(tmp_path)
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setattr(render_mod, "WORK_ROOT", str(tmp_path / "work"))
    work_tree(tmp_path)
    result = run(
        {
            "gds": "build/.ss/run1/out/final/gds/top.gds",
            "image": "build/.ss/run1/layout.svg",
            "format": "svg",
        }
    )
    assert result["state"] == "ok"
    text = (tmp_path / "work" / "build" / ".ss" / "run1" / "layout.svg").read_text()
    assert text.lstrip().startswith("<svg")


def test_missing_gds_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(render_mod, "WORK_ROOT", str(tmp_path / "work"))
    (tmp_path / "work" / "build").mkdir(parents=True)
    result = run(
        {
            "gds": "build/.ss/run1/out/final/gds/missing.gds",
            "image": "build/.ss/run1/layout.png",
            "format": "png",
        }
    )
    assert result["state"] == "missing_gds"


def test_klayout_missing_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    (tmp_path / "empty").mkdir()
    monkeypatch.setattr(render_mod, "WORK_ROOT", str(tmp_path / "work"))
    work_tree(tmp_path)
    result = run(
        {
            "gds": "build/.ss/run1/out/final/gds/top.gds",
            "image": "build/.ss/run1/layout.png",
            "format": "png",
        }
    )
    assert result["state"] == "klayout_missing"
    assert "klayout" in result["message"].lower()


def test_worker_render_module_has_no_klayout_import() -> None:
    import ast

    tree = ast.parse(Path(render_mod.__file__).read_text())
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    assert not any(n == "klayout" or n.startswith("klayout.") for n in names)
    # The script klayout executes is a string; pya lives only inside that string.
    assert "import pya" in render_mod.KLAYOUT_SCRIPT


def test_stub_is_not_the_system_python_module() -> None:
    # Guard against a future "import klayout" sneaking into the worker.
    assert "klayout" not in sys.modules or not hasattr(sys.modules.get("klayout"), "db")
