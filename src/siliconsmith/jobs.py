# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Under section 7 of the GNU AGPL version 3, you are granted the additional
# permission in OUTPUT-EXCEPTION.md: files this module writes into a user's
# project, and the text it copies into them, may be used under Apache-2.0.

"""Long-running job handles (PLAN.md M2-5).

Layout and other long container runs are started detached (`docker run -d`). The host writes
job state under `build/.ss/jobs/<job_id>/job.json` so `job_status` still works after a server
restart. That folder is on the container-writable `build/` mount, so the file is untrusted: the
job id is a 32-hex token from the caller, and the container name is always `ss-job-<id>` (never
taken from the file).
"""

from __future__ import annotations

import asyncio
import json
import re
import time
import uuid
from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path
from typing import Any, Literal, Protocol

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from siliconsmith.paths import (
    FileTooLargeError,
    MissingFileError,
    atomic_write,
    project_lock,
    safe_read,
)
from siliconsmith.result import ToolResult
from siliconsmith.runners.base import ContainerState
from siliconsmith.runners.docker import ResultError, prepare_build_dir, read_result

# Claude Code aborts a stdio call after 30 minutes without progress; Codex tool_timeout_sec
# in the README is 1800 s. A wait call returns after 60 s by default so neither is hit.
PROGRESS_INTERVAL_S = 15.0
WAIT_DEFAULT_S = 60.0
WAIT_MAX_S = 1500.0
JOB_TIMEOUT_MAX_S = 8 * 3600.0
MAX_JOB_BYTES = 64 * 1024
MAX_PROGRESS_BYTES = 8 * 1024
JOB_ID_RE = re.compile(r"^[0-9a-f]{32}$")
VERB_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
JOB_PREFIX = "ss-job-"

Status = Literal["running", "succeeded", "failed", "cancelled", "timeout"]
ProgressFn = Callable[[float, str | None], Awaitable[None]]


class JobRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    job_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    verb: str = Field(min_length=1, max_length=32)
    started_at: float
    timeout_s: float = Field(gt=0)
    status: Status
    finished_at: float | None = None
    exit_code: int | None = None
    error: str | None = None
    progress_message: str | None = None
    result_ok: bool | None = None


class JobRunner(Protocol):
    def start_detached(
        self,
        verb: str,
        request: Mapping[str, Any],
        *,
        project_dir: Path,
        job_id: str,
        timeout_s: float,
    ) -> None: ...

    def inspect_container(self, name: str) -> ContainerState: ...

    def kill_container(self, name: str) -> None: ...

    def remove_container(self, name: str) -> None: ...


def parse_job_id(job_id: str) -> str:
    if not isinstance(job_id, str) or not JOB_ID_RE.match(job_id):
        raise ToolError(
            "job id must be the 32-character hex token returned when the job started, "
            "not a path or a container name"
        )
    return job_id


def container_name(job_id: str) -> str:
    return JOB_PREFIX + parse_job_id(job_id)


def job_rel(job_id: str) -> str:
    return f"build/.ss/jobs/{parse_job_id(job_id)}/job.json"


def as_job_runner(runner: object) -> JobRunner:
    needed = ("start_detached", "inspect_container", "kill_container", "remove_container")
    if not all(callable(getattr(runner, name, None)) for name in needed):
        raise ToolError(
            "this server cannot run background jobs; use the Docker runner (the default)"
        )
    return runner  # type: ignore[return-value]


def _validate_verb(verb: str) -> str:
    if not VERB_RE.match(verb):
        raise ToolError(
            f"unknown worker verb {verb!r}; a verb is a lowercase name such as 'selftest'"
        )
    return verb


def _validate_job_timeout(timeout_s: float) -> float:
    if not isinstance(timeout_s, (int, float)) or timeout_s <= 0 or timeout_s > JOB_TIMEOUT_MAX_S:
        raise ToolError(f"timeout_s must be greater than 0 and at most {JOB_TIMEOUT_MAX_S:.0f} s")
    return float(timeout_s)


def _validate_wait_timeout(timeout_s: float) -> float:
    if not isinstance(timeout_s, (int, float)) or timeout_s <= 0 or timeout_s > WAIT_MAX_S:
        raise ToolError(
            f"timeout_s must be greater than 0 and at most {WAIT_MAX_S:.0f} s "
            f"(Codex tool_timeout_sec is 1800 s; call job_wait again if the job is still running)"
        )
    return float(timeout_s)


def _write_record(project_dir: Path, record: JobRecord) -> None:
    atomic_write(
        project_dir,
        job_rel(record.job_id),
        record.model_dump_json().encode(),
        allow_hidden=True,
    )


def _read_record(project_dir: Path, job_id: str) -> JobRecord:
    rel = job_rel(job_id)
    try:
        raw = safe_read(project_dir, rel, MAX_JOB_BYTES, allow_hidden=True)
    except MissingFileError:
        raise ToolError(
            f"unknown job {job_id!r}; start a long run and use the job_id it returned"
        ) from None
    except FileTooLargeError as exc:
        raise ToolError(f"job state is unreadable: {exc}") from exc
    except ToolError:
        raise
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise ToolError("job state is not valid JSON") from exc
    try:
        record = JobRecord.model_validate(data)
    except ValidationError as exc:
        raise ToolError(
            f"job state is unreadable: {exc.error_count()} validation error(s)"
        ) from exc
    if record.job_id != job_id:
        raise ToolError("job state does not match the requested job id; refusing to use it")
    return record


def _progress_from_worker(project_dir: Path, job_id: str) -> str | None:
    rel = f"build/.ss/{job_id}/progress.json"
    try:
        raw = safe_read(project_dir, rel, MAX_PROGRESS_BYTES, allow_hidden=True)
    except (MissingFileError, FileTooLargeError, ToolError):
        return None
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    message = data.get("message")
    step = data.get("step")
    parts: list[str] = []
    if isinstance(step, str) and step.strip():
        parts.append(step.strip()[:80])
    if isinstance(message, str) and message.strip():
        parts.append(message.strip()[:200])
    return ": ".join(parts) or None


def _progress_line(record: JobRecord) -> str:
    elapsed = max(0.0, time.time() - record.started_at)
    extra = f"; {record.progress_message}" if record.progress_message else ""
    return f"{record.status} {elapsed:.0f}s{extra}"


def start_job(
    runner: JobRunner,
    project_dir: Path,
    verb: str,
    request: Mapping[str, Any],
    *,
    timeout_s: float,
) -> JobRecord:
    """Start a detached worker container and persist a running job record."""
    verb = _validate_verb(verb)
    timeout_s = _validate_job_timeout(timeout_s)
    job_id = uuid.uuid4().hex
    prepare_build_dir(project_dir)
    record = JobRecord(
        job_id=job_id,
        verb=verb,
        started_at=time.time(),
        timeout_s=timeout_s,
        status="running",
    )
    with project_lock(project_dir):
        _write_record(project_dir, record)
    try:
        runner.start_detached(
            verb, request, project_dir=project_dir, job_id=job_id, timeout_s=timeout_s
        )
    except Exception as exc:
        failed = record.model_copy(
            update={"status": "failed", "finished_at": time.time(), "error": str(exc)}
        )
        with project_lock(project_dir):
            _write_record(project_dir, failed)
        if isinstance(exc, ToolError):
            raise
        raise ToolError(str(exc)) from exc
    return record


def _reap(runner: JobRunner, project_dir: Path, record: JobRecord) -> JobRecord:
    """Update a still-open job from Docker and the worker result file."""
    if record.status != "running":
        return record
    name = container_name(record.job_id)
    state = runner.inspect_container(name)
    now = time.time()
    overdue = now - record.started_at > record.timeout_s
    if state.running and not overdue:
        message = _progress_from_worker(project_dir, record.job_id)
        if message != record.progress_message:
            record = record.model_copy(update={"progress_message": message})
            _write_record(project_dir, record)
        return record
    if state.running and overdue:
        runner.kill_container(name)
        runner.remove_container(name)
        record = record.model_copy(
            update={
                "status": "timeout",
                "finished_at": now,
                "exit_code": 137,
                "error": f"job exceeded its {record.timeout_s:.0f} s deadline",
            }
        )
        _write_record(project_dir, record)
        return record
    result: dict[str, Any] | None = None
    try:
        result = read_result(project_dir / "build", record.job_id)
    except ResultError as exc:
        error = f"result rejected: {exc}"
        record = record.model_copy(
            update={
                "status": "failed",
                "finished_at": now,
                "exit_code": state.exit_code,
                "error": error,
            }
        )
        runner.remove_container(name)
        _write_record(project_dir, record)
        return record
    if result is None and not state.exists:
        record = record.model_copy(
            update={
                "status": "failed",
                "finished_at": now,
                "error": "container is gone; the server likely restarted after a crash",
            }
        )
        _write_record(project_dir, record)
        return record
    ok = bool(result.get("ok")) if isinstance(result, dict) and "ok" in result else False
    if result is None:
        record = record.model_copy(
            update={
                "status": "failed",
                "finished_at": now,
                "exit_code": state.exit_code,
                "error": "container exited without a result file",
            }
        )
    else:
        record = record.model_copy(
            update={
                "status": "succeeded" if ok else "failed",
                "finished_at": now,
                "exit_code": state.exit_code,
                "result_ok": ok,
                "error": None if ok else _result_error(result),
            }
        )
    runner.remove_container(name)
    _write_record(project_dir, record)
    return record


def _result_error(result: Mapping[str, Any]) -> str:
    error = result.get("error")
    if isinstance(error, dict):
        message = error.get("message")
        if isinstance(message, str):
            return message
    if isinstance(error, str):
        return error
    return "worker reported ok=false"


def refresh_job(runner: JobRunner, project_dir: Path, job_id: str) -> JobRecord:
    parse_job_id(job_id)
    with project_lock(project_dir):
        record = _read_record(project_dir, job_id)
        return _reap(runner, project_dir, record)


def cancel_job(runner: JobRunner, project_dir: Path, job_id: str) -> JobRecord:
    parse_job_id(job_id)
    with project_lock(project_dir):
        record = _read_record(project_dir, job_id)
        if record.status != "running":
            return record
        name = container_name(record.job_id)
        runner.kill_container(name)
        runner.remove_container(name)
        record = record.model_copy(
            update={"status": "cancelled", "finished_at": time.time(), "exit_code": 137}
        )
        _write_record(project_dir, record)
        return record


async def wait_job(
    runner: JobRunner,
    project_dir: Path,
    job_id: str,
    *,
    timeout_s: float,
    on_progress: ProgressFn | None = None,
    interval_s: float | None = None,
) -> JobRecord:
    """Poll until the job is terminal or `timeout_s` elapses, reporting increasing progress."""
    timeout_s = _validate_wait_timeout(timeout_s)
    interval = PROGRESS_INTERVAL_S if interval_s is None else interval_s
    if interval <= 0:
        raise ToolError("progress interval must be greater than 0")
    deadline = time.monotonic() + timeout_s
    seq = 0
    while True:
        record = await asyncio.to_thread(refresh_job, runner, project_dir, job_id)
        seq += 1
        if on_progress is not None:
            await on_progress(float(seq), _progress_line(record))
        if record.status != "running":
            return record
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return record
        await asyncio.sleep(min(interval, remaining))


def tool_result(record: JobRecord) -> ToolResult:
    """The standard envelope for job_status / job_wait / job_cancel."""
    elapsed = max(0.0, time.time() - record.started_at)
    done = record.status != "running"
    if record.status == "succeeded":
        ok = True
        head = f"Job {record.job_id} succeeded ({record.verb}, {elapsed:.0f} s)."
    elif record.status == "running":
        ok = True
        head = (
            f"Job {record.job_id} still running ({record.verb}, {elapsed:.0f} s). "
            "Call job_wait again to keep waiting."
        )
    elif record.status == "cancelled":
        ok = False
        head = f"Job {record.job_id} was cancelled ({record.verb}, {elapsed:.0f} s)."
    elif record.status == "timeout":
        ok = False
        head = f"Job {record.job_id} timed out after {record.timeout_s:.0f} s ({record.verb})."
    else:
        ok = False
        reason = record.error or "the worker failed"
        head = f"Job {record.job_id} failed ({record.verb}): {reason}"
    lines = [head]
    if record.progress_message:
        lines.append(record.progress_message)
    hints: list[str] = []
    if record.status == "running":
        hints.append(
            "Call job_wait to keep waiting (it sends progress so the client does not time out), "
            "or job_cancel to stop the container."
        )
    details: dict[str, Any] = {
        "job_id": record.job_id,
        "status": record.status,
        "verb": record.verb,
        "elapsed_s": round(elapsed, 3),
        "timeout_s": record.timeout_s,
        "done": done,
        "exit_code": record.exit_code,
        "error": record.error,
        "result_ok": record.result_ok,
        "container": container_name(record.job_id),
    }
    return ToolResult.from_lines(ok, lines, details=details, next_hints=hints)


__all__ = [
    "JOB_ID_RE",
    "JOB_PREFIX",
    "PROGRESS_INTERVAL_S",
    "WAIT_DEFAULT_S",
    "WAIT_MAX_S",
    "ContainerState",
    "JobRecord",
    "JobRunner",
    "as_job_runner",
    "cancel_job",
    "container_name",
    "parse_job_id",
    "refresh_job",
    "start_job",
    "tool_result",
    "wait_job",
]
