# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Run the equivalence soundness corpus or regression set from a path outside the repo.

The ~7,700 soundness checks and ~1,200 regression designs live outside this repository
(#44 / #67-#70). This script is the in-repo way to run them.

    python scripts/run_equiv_corpus.py CORPUS_DIR
    python scripts/run_equiv_corpus.py cases.jsonl

CORPUS_DIR is a folder of cases. Each case is a subdirectory:

    case_name/
      expected.json     {"never": "equivalent"}  or  {"verdict": "not_proven"}
      src/project.v
      src/<name>.v      (name defaults to the folder name)
      netlist.v         optional; without it the case is skipped with reason "no_netlist"

A JSONL file is one JSON object per line with keys:

    name, rtl_dir, netlist, never | verdict

`never` of "equivalent" means a pass (`verdict == equivalent`) is unsound. Any other
`verdict` is compared exactly. Prints a one-line summary and exits 1 if any case is unsound
or if a required key is missing.

The worker is imported in-process. Run this inside the toolchain container (or a venv with
the worker on PYTHONPATH) the same way `tests/fixtures/equiv/check_netlist.py` is run.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from siliconsmith.worker import equiv


def load_cases(root: Path) -> Iterator[dict[str, Any]]:
    """Yield one case dict per JSONL line or per subdirectory of `root`."""
    if root.is_file():
        for line in root.read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if text and not text.startswith("#"):
                yield json.loads(text)
        return
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        spec = folder / "expected.json"
        if not spec.is_file():
            continue
        data = json.loads(spec.read_text(encoding="utf-8"))
        netlist = folder / "netlist.v"
        yield {
            "name": data.get("name", folder.name),
            "rtl_dir": str(folder / "src"),
            "netlist": str(netlist) if netlist.is_file() else None,
            "never": data.get("never"),
            "verdict": data.get("verdict"),
        }


def classify(got: str, case: dict[str, Any]) -> str:
    """`unsound`, `ok` or `mismatch` for one result verdict."""
    never = case.get("never")
    if never == "equivalent" and got == "equivalent":
        return "unsound"
    expected = case.get("verdict")
    if expected is not None and got != expected:
        return "mismatch"
    return "ok"


def run_case(case: dict[str, Any], scratch: Path) -> dict[str, Any]:
    """One `equiv.check` call, or a skipped stub when the netlist is missing."""
    netlist = case.get("netlist")
    if not netlist or not Path(netlist).is_file():
        return {"verdict": None, "ok": False, "reason": "no_netlist", "message": "no netlist"}
    name = str(case["name"])
    rtl = Path(str(case["rtl_dir"]))
    out = scratch / name
    out.mkdir(parents=True, exist_ok=True)
    return equiv.check(rtl, name, Path(netlist), out)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    root = Path(argv[1])
    if not root.exists():
        print(f"no such path: {root}", file=sys.stderr)
        return 2
    counts = {"ok": 0, "unsound": 0, "mismatch": 0, "skipped": 0}
    scratch = Path("build") / "equiv-corpus"
    scratch.mkdir(parents=True, exist_ok=True)
    for case in load_cases(root):
        result = run_case(case, scratch)
        got = result.get("verdict") or ""
        bucket = "skipped" if result.get("reason") == "no_netlist" else classify(got, case)
        counts[bucket] = counts.get(bucket, 0) + 1
        print(f"{case.get('name')}: {bucket} {got} {result.get('reason')}")
    print(
        f"ok={counts['ok']} unsound={counts['unsound']} mismatch={counts['mismatch']} "
        f"skipped={counts['skipped']}"
    )
    return 1 if counts["unsound"] or counts["mismatch"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
