# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Streamable HTTP transport helpers: bind policy, Origin checks, bearer token.

Whoever can call the MCP tools can start containers, so the HTTP listener binds to
loopback unless a bearer token is configured. DNS-rebinding protection is always
turned on explicitly: the MCP SDK only enables it automatically for localhost hosts.
"""

from __future__ import annotations

import hmac
import os
from collections.abc import Mapping, Sequence
from pathlib import Path

import uvicorn
from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

DEFAULT_HTTP_PORT = 8000
DEFAULT_HTTP_PATH = "/mcp"
TOKEN_ENV = "SILICONSMITH_HTTP_TOKEN"

_LOOPBACK_EXACT = frozenset({"127.0.0.1", "localhost", "::1", "0:0:0:0:0:0:0:1", "127.0.0.0"})


class HttpConfigError(ValueError):
    """The HTTP listener was asked to run in an unsafe or incomplete configuration."""


def _strip_brackets(host: str) -> str:
    value = host.strip()
    if value.startswith("[") and value.endswith("]"):
        return value[1:-1]
    return value


def is_loopback(host: str) -> bool:
    """True when `host` only accepts connections from this machine."""
    value = _strip_brackets(host).lower()
    if value in _LOOPBACK_EXACT:
        return True
    # IPv4 loopback is the whole 127.0.0.0/8 block, not only 127.0.0.1.
    if value.startswith("127."):
        parts = value.split(".")
        return len(parts) == 4 and all(part.isdigit() and int(part) <= 255 for part in parts)
    return False


def require_bind_allowed(
    host: str,
    token: str | None,
    allowed_hosts: Sequence[str] | None = None,
) -> None:
    """Refuse a non-loopback bind that has no token, or no Host allow-list."""
    if is_loopback(host):
        return
    if not token:
        raise HttpConfigError(
            "refusing to bind the MCP server on a non-loopback address without a "
            "bearer token; pass --token, --token-file, or SILICONSMITH_HTTP_TOKEN, "
            "or bind to 127.0.0.1"
        )
    if not allowed_hosts:
        raise HttpConfigError(
            "a non-loopback HTTP bind needs --allowed-host (the Host header clients "
            "will send); DNS-rebinding protection is on and will refuse everything else"
        )


def resolve_http_token(
    flag: str | None,
    token_file: Path | None,
    env: Mapping[str, str] | None = None,
) -> str | None:
    """The bearer token from --token, then --token-file, then SILICONSMITH_HTTP_TOKEN."""
    environ = os.environ if env is None else env
    if flag is not None and token_file is not None:
        raise HttpConfigError("pass only one of --token and --token-file, not both")
    if flag is not None:
        token = flag.strip()
        if not token:
            raise HttpConfigError("--token was empty")
        return token
    if token_file is not None:
        try:
            token = token_file.read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise HttpConfigError(f"--token-file {token_file} could not be read: {exc}") from exc
        if not token:
            raise HttpConfigError(f"--token-file {token_file} is empty")
        return token
    from_env = environ.get(TOKEN_ENV, "").strip()
    return from_env or None


def transport_security(
    host: str,
    port: int,
    allowed_hosts: Sequence[str] | None = None,
    allowed_origins: Sequence[str] | None = None,
) -> TransportSecuritySettings:
    """DNS-rebinding settings. Always on, even when the bind address is not localhost."""
    hosts = list(allowed_hosts or ())
    origins = list(allowed_origins or ())
    if is_loopback(host):
        hosts = [
            "127.0.0.1",
            "127.0.0.1:*",
            "localhost",
            "localhost:*",
            "[::1]",
            "[::1]:*",
            *hosts,
        ]
        origins = [
            "http://127.0.0.1",
            "http://127.0.0.1:*",
            "http://localhost",
            "http://localhost:*",
            "http://[::1]",
            "http://[::1]:*",
            *origins,
        ]
        # Also accept the exact host:port pair the client will send.
        hosts.extend((f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"))
        origins.extend(
            (
                f"http://127.0.0.1:{port}",
                f"http://localhost:{port}",
                f"http://[::1]:{port}",
            )
        )
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts,
        allowed_origins=origins,
    )


def _tokens_match(given: str, expected: str) -> bool:
    return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


class BearerTokenMiddleware:
    """Require `Authorization: Bearer <token>` on every HTTP request."""

    def __init__(self, app: ASGIApp, token: str) -> None:
        self.app = app
        self._expected = f"Bearer {token}"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        given = Headers(scope=scope).get("authorization", "")
        if not _tokens_match(given, self._expected):
            response = Response(
                "Unauthorized",
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


def http_app(
    server: MCPServer,
    *,
    host: str,
    port: int,
    token: str | None = None,
    allowed_hosts: Sequence[str] | None = None,
    allowed_origins: Sequence[str] | None = None,
    path: str = DEFAULT_HTTP_PATH,
) -> ASGIApp:
    """The Streamable HTTP ASGI app, with Origin checks and an optional bearer gate."""
    require_bind_allowed(host, token, allowed_hosts)
    app: ASGIApp = server.streamable_http_app(
        streamable_http_path=path,
        host=host,
        transport_security=transport_security(
            host, port, allowed_hosts=allowed_hosts, allowed_origins=allowed_origins
        ),
    )
    if token:
        app = BearerTokenMiddleware(app, token)
    return app


def run_http(app: ASGIApp, host: str, port: int) -> None:
    """Serve `app` with uvicorn. Blocks until the process is stopped."""
    uvicorn.run(app, host=host, port=port, log_level="info")
