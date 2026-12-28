# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Under section 7 of the GNU AGPL version 3, you are granted the additional
# permission in OUTPUT-EXCEPTION.md: files this module writes into a user's
# project, and the text it copies into them, may be used under Apache-2.0.

"""The `render` verb: screenshot a GDS by running the KLayout CLI as a subprocess.

KLayout is GPL-3.0-or-later. This module only `subprocess`es the `klayout` binary. The Python
it passes with `-r` is executed *by KLayout*, inside that process; Siliconsmith never loads
the klayout Python package or `pya`.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

WORK_ROOT = "/work"
FORMATS = ("png", "svg")
DEFAULT_WIDTH = 2000
DEFAULT_HEIGHT = 2000
KLAYOUT_TIMEOUT_S = 90.0
SCRIPT_NAME = "_klayout_render.py"

# Executed by `klayout -b -zz -r`. Names gds_path, image_path, image_format, img_width and
# img_height are set by `klayout -rd`.
KLAYOUT_SCRIPT = r"""# Executed by the KLayout CLI. Siliconsmith never imports this file.
import pya

gds = str(gds_path)
out = str(image_path)
fmt = str(image_format).lower()
width = int(img_width)
height = int(img_height)

ly = pya.Layout()
ly.read(gds)
top = ly.top_cell()
if top is None:
    raise RuntimeError("GDS has no top cell")

if fmt == "png":
    view = pya.LayoutView()
    view.set_config("background-color", "#000000")
    view.set_config("grid-visible", "false")
    view.set_config("grid-show-ruler", "false")
    view.set_config("text-visible", "false")
    view.show_layout(ly, False)
    view.max_hier()
    view.zoom_fit()
    if hasattr(view, "timer"):
        view.timer()
    view.save_image(out, width, height)
elif fmt == "svg":
    bbox = top.bbox()
    if bbox.empty():
        raise RuntimeError("top cell is empty")
    dbu = ly.dbu
    x0 = bbox.left * dbu
    y0 = bbox.bottom * dbu
    x1 = bbox.right * dbu
    y1 = bbox.top * dbu
    span_y = y0 + y1

    def sy(y: float) -> float:
        return span_y - y

    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0} {sy(y1)} {x1 - x0} {y1 - y0}">',
    ]
    colors = ("#66ccff", "#ffcc66", "#66ff99", "#ff6699", "#cccccc")
    for index, layer in enumerate(ly.layer_indexes()):
        color = colors[index % len(colors)]
        iterator = top.begin_shapes_rec(layer)
        while not iterator.at_end():
            poly = iterator.shape().polygon.transformed(iterator.trans())
            pts = [f"{p.x * dbu},{sy(p.y * dbu)}" for p in poly.each_point_hull()]
            if pts:
                parts.append(
                    f'<polygon points="{" ".join(pts)}" fill="{color}" fill-opacity="0.35" '
                    f'stroke="{color}" stroke-width="0.05"/>'
                )
            iterator.next()
    parts.append("</svg>")
    with open(out, "w", encoding="utf-8") as handle:
        handle.write("\n".join(parts) + "\n")
else:
    raise RuntimeError("unsupported format " + fmt)
"""


def work_path(rel: object) -> str:
    """Map a project-relative `build/...` path to the container path under WORK_ROOT."""
    if not isinstance(rel, str) or not rel.startswith("build/"):
        raise ValueError(f"path {rel!r} must be under build/")
    if ".." in rel.split("/") or "\0" in rel or rel.startswith("/"):
        raise ValueError(f"path {rel!r} is not a safe build-relative path")
    return WORK_ROOT.rstrip("/") + "/" + rel


def klayout_command(
    *,
    gds: str,
    image: str,
    fmt: str,
    script: str,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
) -> list[str]:
    """The KLayout CLI argv (a list, never a shell string)."""
    return [
        "klayout",
        "-b",
        "-zz",
        "-rd",
        f"gds_path={gds}",
        "-rd",
        f"image_path={image}",
        "-rd",
        f"image_format={fmt}",
        "-rd",
        f"img_width={width}",
        "-rd",
        f"img_height={height}",
        "-r",
        script,
    ]


def _base(gds: str, image: str, fmt: str) -> dict[str, Any]:
    return {
        "gds": gds,
        "image": image,
        "format": fmt,
        "width": DEFAULT_WIDTH,
        "height": DEFAULT_HEIGHT,
    }


def run(request: dict[str, Any]) -> dict[str, Any]:
    """Screenshot `request['gds']` to `request['image']` in `request['format']`."""
    gds_rel = request.get("gds")
    image_rel = request.get("image")
    fmt_raw = request.get("format", "png")
    if not isinstance(gds_rel, str) or not isinstance(image_rel, str):
        raise ValueError("gds and image must be build-relative paths")
    if not isinstance(fmt_raw, str) or fmt_raw.strip().lower() not in FORMATS:
        raise ValueError(f"format must be png or svg, not {fmt_raw!r}")
    fmt = fmt_raw.strip().lower()
    gds = work_path(gds_rel)
    image = work_path(image_rel)
    if not os.path.isfile(gds):
        return {
            "state": "missing_gds",
            "message": f"{gds_rel} does not exist",
            **_base(gds_rel, image_rel, fmt),
        }
    exe = shutil.which("klayout")
    if exe is None:
        return {
            "state": "klayout_missing",
            "message": "klayout was not found on PATH; pull the pinned LibreLane image",
            **_base(gds_rel, image_rel, fmt),
        }
    out = Path(image)
    out.parent.mkdir(parents=True, exist_ok=True)
    script = out.parent / SCRIPT_NAME
    script.write_text(KLAYOUT_SCRIPT, encoding="utf-8")
    argv = klayout_command(gds=gds, image=image, fmt=fmt, script=str(script))
    argv[0] = exe
    env = os.environ.copy()
    env.setdefault("HOME", "/tmp/home")
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        proc = subprocess.run(
            argv,
            cwd=str(out.parent),
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=KLAYOUT_TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "state": "klayout_failed",
            "message": f"klayout did not finish in {KLAYOUT_TIMEOUT_S:.0f} s",
            **_base(gds_rel, image_rel, fmt),
        }
    except OSError as exc:
        return {
            "state": "klayout_missing",
            "message": f"could not start klayout: {exc}",
            **_base(gds_rel, image_rel, fmt),
        }
    if proc.returncode != 0 or not out.is_file() or out.stat().st_size == 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-5:]
        detail = "; ".join(tail) if tail else f"exit {proc.returncode}"
        return {
            "state": "klayout_failed",
            "message": f"klayout failed: {detail}",
            **_base(gds_rel, image_rel, fmt),
        }
    return {
        "state": "ok",
        "bytes": out.stat().st_size,
        **_base(gds_rel, image_rel, fmt),
    }
