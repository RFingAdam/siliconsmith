# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Streamable HTTP transport: loopback bind, bearer token, Origin checks."""

from __future__ import annotations

import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest
import uvicorn

from siliconsmith.http import (
    DEFAULT_HTTP_PORT,
    HttpConfigError,
    is_loopback,
    require_bind_allowed,
    resolve_http_token,
    transport_security,
)
from siliconsmith.server import build_http_app, build_server, main

pytestmark = pytest.mark.anyio


def test_loopback_hosts() -> None:
    for host in ("127.0.0.1", "localhost", "::1", "[::1]", "127.0.0.2"):
        assert is_loopback(host), host
    for host in ("0.0.0.0", "::", "192.168.1.5", "example.com"):
        assert not is_loopback(host), host


def test_loopback_bind_does_not_need_a_token() -> None:
    require_bind_allowed("127.0.0.1", token=None)
    require_bind_allowed("localhost", token="")


def test_non_loopback_bind_requires_a_token() -> None:
    with pytest.raises(HttpConfigError, match="bearer token"):
        require_bind_allowed("0.0.0.0", token=None)
    with pytest.raises(HttpConfigError, match="bearer token"):
        require_bind_allowed("::", token="")
    require_bind_allowed("0.0.0.0", token="secret", allowed_hosts=["chips.example:*"])


def test_non_loopback_requires_an_allowed_host() -> None:
    with pytest.raises(HttpConfigError, match="--allowed-host"):
        require_bind_allowed("0.0.0.0", token="secret", allowed_hosts=[])
    require_bind_allowed("0.0.0.0", token="secret", allowed_hosts=["chips.example:*"])


def test_dns_rebinding_protection_is_always_on() -> None:
    loopback = transport_security("127.0.0.1", 8000)
    assert loopback.enable_dns_rebinding_protection is True
    assert "127.0.0.1:*" in loopback.allowed_hosts
    assert "http://127.0.0.1:*" in loopback.allowed_origins
    remote = transport_security("0.0.0.0", 9000, allowed_hosts=["chips.local:*"])
    assert remote.enable_dns_rebinding_protection is True
    assert "chips.local:*" in remote.allowed_hosts


def test_token_from_flag_file_and_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SILICONSMITH_HTTP_TOKEN", raising=False)
    assert resolve_http_token(None, None, {}) is None
    assert resolve_http_token("from-flag", None, {"SILICONSMITH_HTTP_TOKEN": "env"}) == "from-flag"
    token_file = tmp_path / "token"
    token_file.write_text("from-file\n")
    assert resolve_http_token(None, token_file, {}) == "from-file"
    assert resolve_http_token(None, None, {"SILICONSMITH_HTTP_TOKEN": "from-env"}) == "from-env"
    with pytest.raises(HttpConfigError, match="could not be read"):
        resolve_http_token(None, tmp_path / "missing", {})
    empty = tmp_path / "empty"
    empty.write_text("  \n")
    with pytest.raises(HttpConfigError, match="empty"):
        resolve_http_token(None, empty, {})
    with pytest.raises(HttpConfigError, match="both"):
        resolve_http_token("a", token_file, {})


def test_server_help_lists_http_options() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "siliconsmith.server", "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    out = proc.stdout
    assert "--transport" in out
    assert "http" in out
    assert "--host" in out
    assert "--port" in out
    assert "--token" in out
    assert "--allowed-host" in out
    assert "--allowed-origin" in out


def test_cli_server_help_lists_http_options() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "siliconsmith.cli", "server", "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--transport" in proc.stdout
    assert "--token" in proc.stdout


def test_main_refuses_non_loopback_without_token(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as info:
        main(["--root", str(tmp_path), "--transport", "http", "--host", "0.0.0.0"])
    assert info.value.code == 2


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_port(host: str, port: int, timeout: float = 8.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise TimeoutError(f"{host}:{port} never accepted a connection")


@pytest.fixture
def http_server(tmp_path: Path) -> Iterator[tuple[str, int, str]]:
    """A live streamable-HTTP server on loopback, no bearer token."""
    port = _free_port()
    app = build_http_app(build_server(tmp_path, None), host="127.0.0.1", port=port)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    _wait_for_port("127.0.0.1", port)
    try:
        yield "127.0.0.1", port, f"http://127.0.0.1:{port}/mcp"
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def _post(url: str, origin: str | None, token: str | None = None) -> urllib.error.HTTPError | None:
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if origin is not None:
        headers["Origin"] = origin
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=b"{}", method="POST", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            response.read()
    except urllib.error.HTTPError as exc:
        return exc
    return None


def test_foreign_origin_is_refused(http_server: tuple[str, int, str]) -> None:
    _host, _port, url = http_server
    error = _post(url, origin="https://evil.example")
    assert error is not None
    assert error.code == 403
    assert b"Origin" in error.read()


def test_loopback_origin_is_not_refused_as_forbidden(http_server: tuple[str, int, str]) -> None:
    _host, port, url = http_server
    error = _post(url, origin=f"http://127.0.0.1:{port}")
    assert error is None or error.code != 403


def test_request_without_origin_is_not_forbidden(http_server: tuple[str, int, str]) -> None:
    _host, _port, url = http_server
    error = _post(url, origin=None)
    assert error is None or error.code != 403


@pytest.fixture
def http_server_with_token(tmp_path: Path) -> Iterator[tuple[str, int, str]]:
    port = _free_port()
    token = "test-token-value"
    app = build_http_app(build_server(tmp_path, None), host="127.0.0.1", port=port, token=token)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    _wait_for_port("127.0.0.1", port)
    try:
        yield "127.0.0.1", port, token
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def test_bearer_token_is_required_when_configured(
    http_server_with_token: tuple[str, int, str],
) -> None:
    _host, port, token = http_server_with_token
    url = f"http://127.0.0.1:{port}/mcp"
    missing = _post(url, origin=None)
    assert missing is not None
    assert missing.code == 401
    wrong = _post(url, origin=None, token="nope")
    assert wrong is not None
    assert wrong.code == 401
    ok = _post(url, origin=None, token=token)
    assert ok is None or ok.code != 401


def test_default_http_port() -> None:
    assert DEFAULT_HTTP_PORT == 8000
