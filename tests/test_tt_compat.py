# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""tt-compat.yml pins Tiny Tapeout's action and tt-support-tools from tt.lock."""

from __future__ import annotations

import re

import yaml
from conftest import REPO_ROOT

from siliconsmith.tt_lock import load_tt_lock

WORKFLOW = REPO_ROOT / ".github" / "workflows" / "tt-compat.yml"


def test_tt_compat_workflow_is_pinned_to_tt_lock() -> None:
    lock = load_tt_lock()
    action = lock["shuttle"]["gds_action_commit"]
    tag = lock["shuttle"]["gds_action_tag"]
    tools = lock["tt_support_tools"]["commit"]
    text = WORKFLOW.read_text()
    data = yaml.safe_load(text)
    assert data["name"] == "tt-compat"
    jobs = data["jobs"]
    assert set(jobs) >= {"export", "gds", "precheck", "gl_test"}
    assert jobs["gds"]["needs"] == "export"
    assert jobs["precheck"]["needs"] == "gds"
    assert jobs["gl_test"]["needs"] == "gds"
    uses = [step.get("uses", "") for job in jobs.values() for step in job.get("steps", [])]
    assert f"TinyTapeout/tt-gds-action@{action}" in uses
    assert f"TinyTapeout/tt-gds-action/precheck@{action}" in uses
    assert f"TinyTapeout/tt-gds-action/gl_test@{action}" in uses
    assert tools in text
    assert f"# {tag}" in text or tag in text
    assert re.search(rf"tools-ref:\s*{tools}", text)
    assert "tools-ref: main" not in text
    assert "export_tt_counter" in text
    assert "never orders or submits" in text.lower()
    for job in jobs.values():
        assert job["runs-on"] == "ubuntu-24.04"


def test_tt_compat_gds_job_makes_a_git_repo() -> None:
    """tt-support-tools harden() requires Repo(workspace) with a commit and a remote."""
    gds = yaml.safe_load(WORKFLOW.read_text())["jobs"]["gds"]
    runs = "\n".join(str(step.get("run", "")) for step in gds["steps"])
    assert "git init" in runs
    assert "git commit" in runs
    assert "git remote add origin" in runs


def test_tt_compat_does_not_auto_submit() -> None:
    text = WORKFLOW.read_text().lower()
    assert "tinytapeout.com/runs" not in text
    assert "app.tinytapeout.com" not in text
    assert "purchase" not in text
    assert "stripe" not in text
