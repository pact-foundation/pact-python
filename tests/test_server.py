"""
Tests for `pact._server` module.
"""

from __future__ import annotations

import json
from contextvars import ContextVar
from typing import Any
from unittest.mock import MagicMock

import aiohttp
import pytest

from pact._server import MessageProducer, StateCallback
from pact.types import Message


def test_message_default_init() -> None:
    handler = MagicMock()
    server = MessageProducer(handler)

    assert server.host == "localhost"
    assert server.port > 1024  # Random non-privileged port
    assert server.url == f"http://{server.host}:{server.port}/_pact/message"


@pytest.mark.asyncio
async def test_message_invalid_path_http() -> None:
    handler = MagicMock(return_value="Not OK")
    server = MessageProducer(handler)

    with server:
        async with (
            aiohttp.ClientSession() as session,
            session.get(server.url) as response,
        ):
            assert response.status == 404
    handler.assert_not_called()


@pytest.mark.asyncio
async def test_message_get_http() -> None:
    handler = MagicMock(return_value=b"Pact Python is awesome!")
    server = MessageProducer(handler)

    with server:
        async with (
            aiohttp.ClientSession() as session,
            session.get(server.url) as response,
        ):
            assert response.status == 404

    handler.assert_not_called()


@pytest.mark.asyncio
async def test_message_post_http() -> None:
    handler = MagicMock(
        return_value={
            "contents": json.dumps({"hello": "world"}).encode(),
            "metadata": None,
            "content_type": "application/json",
        }
    )
    server = MessageProducer(handler)

    with server:
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                server.url,
                data=json.dumps({
                    "description": "A simple message",
                }),
            ) as response,
        ):
            assert response.status == 200
            assert await response.text() == '{"hello": "world"}'

    handler.assert_called_once()
    assert handler.call_args.args == ("A simple message", {})


@pytest.mark.asyncio
async def test_message_post_handler_raises() -> None:
    """
    A failing handler must produce a 500, not a truncated 200.

    The response line used to be sent before the handler was called, so any
    exception left the client with a half-written response and the Pact core
    reported it as `error sending request for url`. See #1665.
    """
    handler = MagicMock(side_effect=RuntimeError("handler is broken"))
    server = MessageProducer(handler)

    with server:
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                server.url,
                data=json.dumps({"description": "A simple message"}),
            ) as response,
        ):
            assert response.status == 500
            assert "handler is broken" in await response.text()

    handler.assert_called_once()


@pytest.mark.parametrize(
    ("message", "match"),
    [
        pytest.param(
            {"contents": "not bytes", "metadata": None, "content_type": None},
            "expected bytes",
            id="str_contents",
        ),
        pytest.param(
            {"contents": b"", "metadata": {"key": object()}, "content_type": None},
            "TypeError",
            id="unserialisable_metadata",
        ),
    ],
)
@pytest.mark.asyncio
async def test_message_post_unserialisable_message(
    message: dict[str, Any],
    match: str,
) -> None:
    """
    A message which cannot be serialised must produce a 500.

    The handler itself succeeds here; it is the response which cannot be built,
    and that must not leave the client with a truncated 200 either.
    """
    handler = MagicMock(return_value=message)
    server = MessageProducer(handler)

    with server:
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                server.url,
                data=json.dumps({"description": "A simple message"}),
            ) as response,
        ):
            assert response.status == 500
            assert match in await response.text()

    handler.assert_called_once()


def test_callback_default_init() -> None:
    handler = MagicMock()
    server = StateCallback(handler)

    assert server.host == "localhost"
    assert server.port > 1024  # Random non-privileged port
    assert server.url == f"http://{server.host}:{server.port}/_pact/state"


@pytest.mark.asyncio
async def test_callback_invalid_http() -> None:
    handler = MagicMock(return_value=None)
    server = StateCallback(handler)

    with server:
        async with (
            aiohttp.ClientSession() as session,
            session.get(server.url) as response,
        ):
            assert response.status == 404
    handler.assert_not_called()


@pytest.mark.asyncio
async def test_callback_get_http() -> None:
    handler = MagicMock(return_value=None)
    server = StateCallback(handler)

    with server:
        async with (
            aiohttp.ClientSession() as session,
            session.get(server.url) as response,
        ):
            assert response.status == 404

    handler.assert_not_called()


@pytest.mark.asyncio
async def test_callback_post() -> None:
    handler = MagicMock(return_value=None)
    server = StateCallback(handler)

    with server:
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                server.url,
                json={
                    "state": "user exists",
                    "action": "setup",
                    "params": {
                        "id": 123,
                    },
                },
            ) as response,
        ):
            assert response.status == 200

    handler.assert_called_once()
    assert handler.call_args.args == (
        "user exists",
        "setup",
        {"id": 123},
    )


@pytest.mark.asyncio
async def test_callback_post_handler_raises() -> None:
    """A failing state handler must produce a 500."""
    handler = MagicMock(side_effect=RuntimeError("state setup is broken"))
    server = StateCallback(handler)

    with server:
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                server.url,
                json={"state": "user exists", "action": "setup", "params": {}},
            ) as response,
        ):
            assert response.status == 500
            assert "state setup is broken" in await response.text()

    handler.assert_called_once()


@pytest.mark.asyncio
async def test_message_preserves_context_vars() -> None:
    var: ContextVar[str] = ContextVar("message_var")
    seen: list[str] = []

    def handler(_name: str, _metadata: dict[str, Any] | None) -> Message:
        seen.append(var.get())
        var.set("mutated")
        return Message(contents=b"ok", metadata=None, content_type=None)

    token = var.set("expected")
    try:
        server = MessageProducer(handler)
        with server:
            async with (
                aiohttp.ClientSession() as session,
                session.post(
                    server.url,
                    data=json.dumps({"description": "msg"}),
                ) as response,
            ):
                assert response.status == 200

        assert seen == ["expected"]
        assert var.get() == "expected"
    finally:
        var.reset(token)


@pytest.mark.asyncio
async def test_callback_preserves_context_vars() -> None:
    var: ContextVar[str] = ContextVar("state_var")
    seen: list[str] = []

    def handler(
        _state: str,
        _action: str,
        _params: dict[str, Any] | None,
    ) -> None:
        seen.append(var.get())
        var.set("mutated")

    token = var.set("expected")
    try:
        server = StateCallback(handler)
        with server:
            async with aiohttp.ClientSession() as session:
                # The second call must not see the first call's write.
                for _ in range(2):
                    async with session.post(
                        server.url,
                        json={"state": "s", "action": "setup", "params": {}},
                    ) as response:
                        assert response.status == 200

        assert seen == ["expected", "expected"]
        assert var.get() == "expected"
    finally:
        var.reset(token)
