"""
Unit tests for the pact.verifier module.

These tests perform only very basic checks to ensure that the FFI module is
working correctly. They are not intended to test the Verifier API much, as
that is handled by the compatibility suite.
"""

from __future__ import annotations

import asyncio
import json
import nturl2path
import re
import threading
from contextlib import nullcontext
from contextvars import ContextVar
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, TypeVar
from unittest.mock import patch

import pytest
import requests

from pact import Pact, generate, match
from pact.types import URL, Message
from pact.verifier import Verifier

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

_R = TypeVar("_R")

ASSETS_DIR = Path(__file__).parent / "assets"


@pytest.fixture
def verifier() -> Verifier:
    return Verifier("Tester")


def test_str_repr(verifier: Verifier) -> None:
    assert str(verifier) == "Verifier(Tester)"
    assert re.match(
        r"<Verifier: Tester, handle=VerifierHandle\(0x[0-9a-f]+\)>",
        repr(verifier),
    )


def test_set_provider_info(verifier: Verifier) -> None:
    url = "http://localhost:8888/api"
    verifier.add_transport(url=url)
    verifier.verify()


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        pytest.param(
            "http://localhost:8888/api",
            {"transport": "http", "port": 8888, "path": "/api", "scheme": "http"},
            id="http",
        ),
        pytest.param(
            "https://localhost",
            {"transport": "http", "port": 443, "path": "/", "scheme": "https"},
            id="https-default-port",
        ),
        pytest.param(
            URL("http://LocalHost/a%20b"),
            {"transport": "http", "port": 80, "path": "/a b", "scheme": "http"},
            id="pact-url",
        ),
        pytest.param(
            "grpc://localhost:50051",
            {"transport": "grpc", "port": 50051, "path": "/", "scheme": "grpc"},
            id="grpc",
        ),
    ],
)
def test_add_transport_from_url(
    verifier: Verifier,
    url: str | URL,
    expected: dict[str, Any],
) -> None:
    verifier.add_transport(url=url)
    assert verifier._transports[-1] == expected  # noqa: SLF001


def test_add_transport_host_mismatch(verifier: Verifier) -> None:
    with pytest.raises(ValueError, match="Host mismatch"):
        verifier.add_transport(url="http://example.com:8080")


@pytest.mark.parametrize("method", ["add_source", "broker_source"])
@pytest.mark.parametrize(
    ("url", "credential"),
    [
        pytest.param("http://user@localhost:8080/pact.json", "username", id="username"),
        pytest.param(
            "http://user:pass@localhost:8080/pact.json",
            "password",
            id="password",
        ),
        pytest.param(
            URL("http://user@localhost:8080/pact.json"),
            "username",
            id="pact-url-username",
        ),
    ],
)
def test_rejects_credentials_in_url_and_arguments(
    verifier: Verifier,
    method: str,
    url: str | URL,
    credential: str,
) -> None:
    with pytest.raises(ValueError, match=f"both `{credential}` and a {credential}"):
        getattr(verifier, method)(url, **{credential: "other"})


class _StrOnly:
    def __init__(self, value: str) -> None:
        self._value = value

    def __str__(self) -> str:
        return self._value


def test_add_source_file_url_missing(verifier: Verifier) -> None:
    with pytest.raises(ValueError, match="Invalid source"):
        verifier.add_source("file:///nonexistent/pact.json")


def test_add_source_file_url(verifier: Verifier, tmp_path: Path) -> None:
    pact_file = tmp_path / "a pact.json"
    pact_file.write_text("{}")
    with patch("pact_ffi.verifier_add_file_source") as mock_add:
        verifier.add_source(pact_file.as_uri())
    mock_add.assert_called_once_with(verifier._handle, str(pact_file))  # noqa: SLF001


def test_add_source_windows_file_url(verifier: Verifier) -> None:
    # `nturl2path` is the Windows implementation of `url2pathname`.
    with (
        patch("urllib.request.url2pathname", nturl2path.url2pathname),
        patch.object(verifier, "_add_source_local") as mock_local,
    ):
        verifier.add_source("file:///C:/pacts/a%20pact.json")
    mock_local.assert_called_once_with("C:\\pacts\\a pact.json")


def test_add_source_windows_path_is_local(verifier: Verifier) -> None:
    with patch.object(verifier, "_add_source_local") as mock_local:
        verifier.add_source("C:\\pacts")
    mock_local.assert_called_once_with("C:\\pacts")


@pytest.mark.parametrize(
    "source",
    [
        pytest.param(42, id="int"),
        pytest.param(b"http://localhost/pact.json", id="bytes"),
        pytest.param(_StrOnly("http://localhost/pact.json"), id="custom-str"),
    ],
)
def test_add_source_invalid_type(verifier: Verifier, source: object) -> None:
    with pytest.raises(TypeError, match="Invalid source type"):
        verifier.add_source(source)  # type: ignore[call-overload]


@pytest.mark.parametrize(
    "handler",
    [
        pytest.param(42, id="int"),
        pytest.param(b"http://localhost", id="bytes"),
        pytest.param(Path("pacts/state"), id="path"),
        pytest.param(_StrOnly("http://localhost/_pact/state"), id="custom-str"),
    ],
)
def test_state_handler_invalid_type(verifier: Verifier, handler: object) -> None:
    with pytest.raises(TypeError, match="Invalid handler type"):
        verifier.state_handler(handler, body=True)  # type: ignore[call-overload]


def test_add_provider_transport(verifier: Verifier) -> None:
    # HTTP
    verifier.add_transport(
        protocol="http",
        port=1234,
        path="/api",
        scheme="http",
    )

    # HTTPS
    verifier.add_transport(
        protocol="http",
        port=4321,
        path="/api",
        scheme="https",
    )

    # message
    verifier.add_transport(
        protocol="message",
    )

    # gRPC
    verifier.add_transport(
        protocol="grpc",
        port=1234,
    )


def test_set_filter(verifier: Verifier) -> None:
    verifier.filter("test_filter")
    verifier.filter("test_filter", state="test_value")
    verifier.filter("no_state", no_state=True)


def test_set_state(verifier: Verifier) -> None:
    verifier.state_handler("test_state", body=True)


def test_disable_ssl_verification(verifier: Verifier) -> None:
    verifier.disable_ssl_verification()


def test_set_request_timeout(verifier: Verifier) -> None:
    verifier.set_request_timeout(1000)


def test_set_coloured_output(verifier: Verifier) -> None:
    verifier.set_coloured_output(enabled=True)
    verifier.set_coloured_output(enabled=False)


def test_set_error_on_empty_pact(verifier: Verifier) -> None:
    verifier.set_error_on_empty_pact(enabled=True)
    verifier.set_error_on_empty_pact(enabled=False)


def test_set_publish_options(verifier: Verifier) -> None:
    verifier.set_publish_options(
        version="1.0.0",
        url="http://localhost:8080/build/1234",
        branch="main",
        tags=["main", "test", "prod"],
    )


def test_filter_consumers(verifier: Verifier) -> None:
    verifier.filter_consumers("consumer1")
    verifier.filter_consumers("consumer1", "consumer2")


def test_add_custom_header(verifier: Verifier) -> None:
    verifier.add_custom_header("Authorization", "Bearer: 1234")


def test_add_custom_headers(verifier: Verifier) -> None:
    verifier.add_custom_headers({
        "Authorization": "Bearer: 1234",
        "Content-Type": "application/json",
    })


def test_add_source(verifier: Verifier) -> None:
    # URL
    verifier.add_source("http://localhost:8080/pact.json")

    # File
    verifier.add_source(ASSETS_DIR / "pacts" / "basic.json")

    # Directory
    verifier.add_source(ASSETS_DIR / "pacts")


def test_broker_source(verifier: Verifier) -> None:
    verifier.broker_source("http://localhost:8080")
    verifier.broker_source(
        "http://localhost:8080",
        username="user",
        password="password",  # noqa: S106
    )
    verifier.broker_source(
        "http://localhost:8080",
        token="1234",  # noqa: S106
    )


def test_broker_source_selector(verifier: Verifier) -> None:
    (
        verifier
        .broker_source("http://localhost:8080", selector=True)
        .consumer_tags("main", "test")
        .provider_tags("main", "test")
        .consumer_versions('{"latest": true}')
        .build()
    )


def test_verify(verifier: Verifier) -> None:
    verifier.add_transport(url="http://localhost:8080")
    verifier.verify()


@pytest.mark.parametrize(
    "message_first",
    [
        pytest.param(True, id="message_handler_before_add_transport"),
        pytest.param(False, id="add_transport_before_message_handler"),
    ],
)
def test_verify_http_primary_regardless_of_order(
    verifier: Verifier,
    *,
    message_first: bool,
) -> None:
    """
    The HTTP transport must always be the primary provider info.

    The internal `message` transport added by `message_handler` must never
    become the primary transport, regardless of the order in which
    `message_handler` and `add_transport` are called.
    """
    if message_first:
        verifier.message_handler(
            lambda name, metadata: Message(  # noqa: ARG005
                contents=b"",
                metadata=None,
                content_type=None,
            )
        )
        verifier.add_transport(url="http://localhost:8080")
    else:
        verifier.add_transport(url="http://localhost:8080")
        verifier.message_handler(
            lambda name, metadata: Message(  # noqa: ARG005
                contents=b"",
                metadata=None,
                content_type=None,
            )
        )

    with (
        patch("pact_ffi.verifier_set_provider_info") as mock_set_info,
        patch("pact_ffi.verifier_add_provider_transport") as mock_add_transport,
        patch("pact_ffi.verifier_execute"),
    ):
        verifier.verify()

    mock_set_info.assert_called_once()
    # The primary transport's port (4th positional arg) must be the HTTP one.
    assert mock_set_info.call_args[0][4] == 8080

    # The internal message transport must be added as a secondary transport.
    assert mock_add_transport.call_count == 1
    assert mock_add_transport.call_args[0][1] == "message"


def test_verify_message_only(verifier: Verifier) -> None:
    """A message-only verification must still work."""
    verifier.message_handler(
        lambda name, metadata: Message(  # noqa: ARG005
            contents=b"",
            metadata=None,
            content_type=None,
        )
    )

    with (
        patch("pact_ffi.verifier_set_provider_info") as mock_set_info,
        patch("pact_ffi.verifier_add_provider_transport") as mock_add_transport,
        patch("pact_ffi.verifier_execute"),
    ):
        verifier.verify()

    mock_set_info.assert_called_once()
    mock_add_transport.assert_not_called()


@pytest.mark.parametrize(
    ("handler", "match"),
    [
        pytest.param(
            {"a-message": {"field": "value"}},
            r"missing the 'contents' key",
            id="dict_without_contents",
        ),
        pytest.param(
            {"a-message": 42},
            r"expected a callable, bytes, or a Message dictionary, got int",
            id="unsupported_value_type",
        ),
    ],
)
def test_message_handler_invalid_dict_value(
    verifier: Verifier,
    handler: dict[str, Any],
    match: str,
) -> None:
    """
    Invalid handler values must be rejected when the handler is set.

    Deferring the error to verification time hides the cause behind a failed
    interaction. See #1665.
    """
    with pytest.raises(TypeError, match=match):
        verifier.message_handler(handler)


def test_message_handler_unknown_message(verifier: Verifier) -> None:
    """A message with no handler must name the messages which do have one."""
    verifier.message_handler({"a-message": b"", "b-message": b""})
    producer = verifier._message_producer  # noqa: SLF001
    assert not isinstance(producer, nullcontext)
    handler = producer._handler  # noqa: SLF001

    with pytest.raises(KeyError, match=r"Known messages: a-message, b-message"):
        handler("c-message", None)


def test_logs(verifier: Verifier) -> None:
    logs = verifier.logs
    assert logs == ""


def test_output(verifier: Verifier) -> None:
    output = verifier.output()
    assert output == ""


@pytest.mark.parametrize(
    ("selector_calls", "expected_selectors"),
    [
        pytest.param(
            [{"consumer": "test-consumer"}],
            [{"consumer": "test-consumer"}],
            id="single_parameter",
        ),
        pytest.param(
            [{"consumer": "test-consumer", "branch": "main", "latest": True}],
            [{"consumer": "test-consumer", "branch": "main", "latest": True}],
            id="multiple_parameters",
        ),
        pytest.param(
            [{"deployed_or_released": True, "fallback_tag": "latest"}],
            [{"deployedOrReleased": True, "fallbackTag": "latest"}],
            id="camelcase_conversion",
        ),
        pytest.param(
            [
                {"branch": "main", "latest": True},
                {"branch": "feature-branch", "latest": True},
                {"deployed": True},
            ],
            [
                {"branch": "main", "latest": True},
                {"branch": "feature-branch", "latest": True},
                {"deployed": True},
            ],
            id="multiple_selectors",
        ),
        pytest.param(
            [
                {
                    "consumer": "test-consumer",
                    "tag": "v1.0",
                    "fallback_tag": "latest",
                    "latest": True,
                    "deployed_or_released": True,
                    "deployed": True,
                    "released": True,
                    "environment": "staging",
                    "main_branch": True,
                    "branch": "feature-123",
                    "matching_branch": True,
                    "fallback_branch": "develop",
                }
            ],
            [
                {
                    "consumer": "test-consumer",
                    "tag": "v1.0",
                    "fallbackTag": "latest",
                    "latest": True,
                    "deployedOrReleased": True,
                    "deployed": True,
                    "released": True,
                    "environment": "staging",
                    "mainBranch": True,
                    "branch": "feature-123",
                    "matchingBranch": True,
                    "fallbackBranch": "develop",
                }
            ],
            id="all_parameters",
        ),
        pytest.param(
            [
                {
                    "consumer": "test-consumer",
                    "branch": "main",
                    "tag": None,
                    "latest": None,
                }
            ],
            [{"consumer": "test-consumer", "branch": "main"}],
            id="none_values_excluded",
        ),
    ],
)
def test_consumer_version(
    verifier: Verifier,
    selector_calls: list[dict[str, Any]],
    expected_selectors: list[dict[str, Any]],
) -> None:
    """Test consumer_version with various parameter combinations and selector counts."""
    with patch("pact_ffi.verifier_broker_source_with_selectors") as mock_ffi:
        selector_builder = verifier.broker_source(
            "http://localhost:8080",
            selector=True,
        )

        # Call consumer_version for each set of parameters
        for params in selector_calls:
            selector_builder.consumer_version(**params)

        selector_builder.build()
        # We call the hook explicitly to trigger the FFI call
        assert verifier._broker_source_hook is not None  # noqa: SLF001
        verifier._broker_source_hook()  # noqa: SLF001

        # Verify FFI was called with correct selectors
        mock_ffi.assert_called_once()
        selectors = [json.loads(s) for s in mock_ffi.call_args[0][9]]

        assert len(selectors) == len(expected_selectors)
        for actual, expected in zip(selectors, expected_selectors, strict=True):
            assert actual == expected
            # For None value test case, verify excluded keys
            if "tag" not in expected and "latest" not in expected:
                assert "tag" not in actual
                assert "latest" not in actual


def test_async_state_handler(verifier: Verifier) -> None:
    var: ContextVar[str] = ContextVar("verifier_state_var")
    calls: list[tuple[str, str, str]] = []

    async def handle_state(state: str, action: str) -> None:
        await asyncio.sleep(0)
        calls.append((state, action, var.get()))

    async def handle_named_state(
        action: str,
        parameters: dict[str, Any] | None,
    ) -> None:
        await asyncio.sleep(0)
        calls.append(("named", action, f"{var.get()}:{parameters}"))

    verifier.state_handler(handle_state, teardown=True)
    fn_callback = verifier._state_handler  # noqa: SLF001
    assert not isinstance(fn_callback, nullcontext)

    token = var.set("ctx-val")
    try:
        with fn_callback:
            resp = requests.post(
                fn_callback.url,
                json={"state": "user exists", "action": "setup", "params": None},
                timeout=2,
            )
            assert resp.status_code == 200

        verifier.state_handler({"user exists": handle_named_state}, teardown=True)
        dict_callback = verifier._state_handler  # noqa: SLF001
        assert not isinstance(dict_callback, nullcontext)
        with dict_callback:
            resp = requests.post(
                dict_callback.url,
                json={
                    "state": "user exists",
                    "action": "teardown",
                    "params": {"id": 1},
                },
                timeout=2,
            )
            assert resp.status_code == 200
    finally:
        var.reset(token)

    assert calls == [
        ("user exists", "setup", "ctx-val"),
        ("named", "teardown", "ctx-val:{'id': 1}"),
    ]


def test_async_message_handler(verifier: Verifier) -> None:
    var: ContextVar[str] = ContextVar("verifier_msg_var")

    async def produce_one(name: str, metadata: dict[str, Any] | None) -> Message:
        await asyncio.sleep(0)
        return Message(
            contents=f"{name}:{var.get()}".encode(),
            metadata=metadata,
            content_type="text/plain",
        )

    async def produce_mapped(metadata: dict[str, Any] | None) -> Message:
        await asyncio.sleep(0)
        return Message(
            contents=var.get().encode(),
            metadata=metadata,
            content_type="text/plain",
        )

    token = var.set("msg-ctx")
    try:
        verifier.message_handler(produce_one)
        fn_producer = verifier._message_producer  # noqa: SLF001
        assert not isinstance(fn_producer, nullcontext)
        with fn_producer:
            resp = requests.post(
                fn_producer.url,
                json={"description": "hello"},
                timeout=2,
            )
            assert resp.status_code == 200
            assert resp.content == b"hello:msg-ctx"

        verifier.message_handler({"greeting": produce_mapped})
        dict_producer = verifier._message_producer  # noqa: SLF001
        assert not isinstance(dict_producer, nullcontext)
        with dict_producer:
            resp = requests.post(
                dict_producer.url,
                json={"description": "greeting"},
                timeout=2,
            )
            assert resp.status_code == 200
            assert resp.content == b"msg-ctx"
    finally:
        var.reset(token)


def test_handlers_use_custom_runner(verifier: Verifier) -> None:
    runs: list[str] = []

    def runner(async_fn: Callable[[], Awaitable[_R]]) -> _R:
        runs.append("run")

        async def main() -> _R:
            return await async_fn()

        return asyncio.run(main())

    async def handle_state() -> None:
        await asyncio.sleep(0)

    async def produce(name: str) -> Message:
        await asyncio.sleep(0)
        return Message(contents=name.encode(), metadata=None, content_type=None)

    verifier.state_handler(handle_state, teardown=True, runner=runner)
    state_callback = verifier._state_handler  # noqa: SLF001
    assert not isinstance(state_callback, nullcontext)
    with state_callback:
        resp = requests.post(
            state_callback.url,
            json={"state": "user exists", "action": "setup", "params": None},
            timeout=2,
        )
        assert resp.status_code == 200

    verifier.message_handler({"hello": produce}, runner=runner)
    producer = verifier._message_producer  # noqa: SLF001
    assert not isinstance(producer, nullcontext)
    with producer:
        resp = requests.post(producer.url, json={"description": "hello"}, timeout=2)
        assert resp.status_code == 200
        assert resp.content == b"hello"

    assert runs == ["run", "run"]


def test_state_handler_url_rejects_runner(verifier: Verifier) -> None:
    def runner(_async_fn: Callable[[], Awaitable[_R]]) -> _R:
        raise NotImplementedError

    with pytest.raises(ValueError, match="`runner` parameter must be `None`"):
        verifier.state_handler(
            "http://localhost:8080/_pact/state",
            body=True,
            runner=runner,  # type: ignore[call-overload]
        )


def _setup_returns_task_id(
    action: Literal["setup", "teardown"],
    seen_task_ids: list[str],
) -> dict[str, str] | None:
    if action == "setup":
        seen_task_ids.append("task-from-state")
        return {"taskId": "task-from-state"}
    return None


async def _async_setup_returns_task_id(
    action: Literal["setup", "teardown"],
    seen_task_ids: list[str],
) -> dict[str, str] | None:
    await asyncio.sleep(0)
    return _setup_returns_task_id(action, seen_task_ids)


@pytest.mark.parametrize(
    ("as_dict", "is_async"),
    [
        pytest.param(False, False, id="function"),
        pytest.param(True, False, id="dict"),
        pytest.param(False, True, id="async-function"),
    ],
)
def test_state_handler_return_value_injects_provider_state(
    tmp_path: Path,
    *,
    as_dict: bool,
    is_async: bool,
) -> None:
    pact = Pact("task-consumer", "task-provider").with_specification("V4")
    (
        pact
        .upon_receiving("a request for an existing task")
        .given("a task exists")
        .with_request(
            "GET",
            match.like(
                "/tasks/example-id",
                generator=generate.provider_state("/tasks/${taskId}"),
            ),
        )
        .will_respond_with(200)
    )
    with pact.serve() as srv:
        requests.get(f"{srv.url}/tasks/example-id", timeout=5)
    pact.write_file(tmp_path)

    seen_paths: list[str] = []

    class Provider(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            seen_paths.append(self.path)
            self.send_response(200 if self.path == "/tasks/task-from-state" else 404)
            self.send_header("Content-Length", "0")
            self.end_headers()

    provider = ThreadingHTTPServer(("127.0.0.1", 0), Provider)
    threading.Thread(target=provider.serve_forever, daemon=True).start()

    seen_task_ids: list[str] = []
    setup = partial(
        _async_setup_returns_task_id if is_async else _setup_returns_task_id,
        seen_task_ids=seen_task_ids,
    )
    verifier = (
        Verifier("task-provider", host="127.0.0.1")
        .add_transport(url=f"http://127.0.0.1:{provider.server_address[1]}")
        .add_source(tmp_path)
    )
    if as_dict:
        verifier.state_handler({"a task exists": setup}, teardown=True)
    else:
        verifier.state_handler(setup, teardown=True)

    try:
        verifier.verify()
    finally:
        provider.shutdown()

    assert seen_task_ids == ["task-from-state"]
    assert seen_paths == ["/tasks/task-from-state"]
