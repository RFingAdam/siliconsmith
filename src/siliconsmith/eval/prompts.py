# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Load the packaged agent-benchmark prompt set."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from importlib.resources import files
from typing import Any

import yaml

ID_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_")


@dataclass(frozen=True)
class PromptSource:
    name: str
    license: str
    url: str
    problem: str = ""
    attribution: str = ""


@dataclass(frozen=True)
class Prompt:
    id: str
    title: str
    project: str
    frontend: str
    prompt: str
    source: PromptSource

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> Prompt:
        """Build a Prompt from a loaded YAML mapping. Raises ValueError if a field is missing."""
        try:
            src_raw = data["source"]
            if not isinstance(src_raw, Mapping):
                raise ValueError("source must be a mapping")
            source = PromptSource(
                name=str(src_raw["name"]),
                license=str(src_raw["license"]),
                url=str(src_raw.get("url", "")),
                problem=str(src_raw.get("problem", "")),
                attribution=str(src_raw.get("attribution", "")).strip(),
            )
            prompt = cls(
                id=str(data["id"]),
                title=str(data["title"]),
                project=str(data["project"]),
                frontend=str(data.get("frontend", "verilog")),
                prompt=str(data["prompt"]).strip(),
                source=source,
            )
        except KeyError as exc:
            raise ValueError(f"prompt is missing {exc.args[0]!r}") from exc
        _check(prompt)
        return prompt


def _check(prompt: Prompt) -> None:
    if not prompt.id or set(prompt.id) - ID_CHARS or prompt.id[0].isdigit():
        raise ValueError(f"invalid prompt id {prompt.id!r}")
    if prompt.id != prompt.project:
        raise ValueError(f"prompt {prompt.id}: project must match id")
    if not prompt.title or not prompt.prompt:
        raise ValueError(f"prompt {prompt.id}: title and prompt text are required")
    if prompt.frontend != "verilog":
        raise ValueError(f"prompt {prompt.id}: only the verilog frontend is used in this set")
    if prompt.source.license == "MIT" and "MIT" not in prompt.source.attribution:
        raise ValueError(f"prompt {prompt.id}: MIT source needs MIT in the attribution")


def load_prompts() -> list[Prompt]:
    """Every packaged `*.yaml` prompt, sorted by id."""
    root = files("siliconsmith.eval").joinpath("prompts")
    prompts: list[Prompt] = []
    for item in sorted(root.iterdir(), key=lambda p: p.name):
        if item.name.endswith(".yaml"):
            data = yaml.safe_load(item.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError(f"{item.name}: expected a mapping")
            prompts.append(Prompt.from_mapping(data))
    if not prompts:
        raise ValueError("no packaged agent-benchmark prompts")
    return prompts
