"""
Tests of pact._util functions.
"""

from __future__ import annotations

import asyncio
import sys
import threading
import types
from contextvars import ContextVar
from functools import partial
from typing import TYPE_CHECKING, Any, NamedTuple
from unittest.mock import AsyncMock

import pytest

from pact._util import (
    apply_args,
    strftime_to_simple_date_format,
    strip_url_credentials,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine, Generator


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        pytest.param(
            "http://localhost:8080",
            ("http://localhost:8080", None, None),
            id="no-credentials",
        ),
        pytest.param(
            "http://user@broker:9292",
            ("http://broker:9292", "user", None),
            id="username",
        ),
        pytest.param(
            "http://user:pass@broker:9292/",
            ("http://broker:9292/", "user", "pass"),
            id="username-password",
        ),
        pytest.param(
            "http://:pass@broker/",
            ("http://broker/", None, "pass"),
            id="password-only",
        ),
        pytest.param(
            "https://us%40er:p%3Ass@broker.example.com/pacts?latest=true",
            ("https://broker.example.com/pacts?latest=true", "us@er", "p:ss"),
            id="percent-encoded",
        ),
        pytest.param(
            "http://LocalHost:8000/api/v1",
            ("http://localhost:8000/api/v1", None, None),
            id="uppercase-host",
        ),
        pytest.param(
            "https://example.com:443/a%20b/c",
            ("https://example.com/a%20b/c", None, None),
            id="default-port",
        ),
        pytest.param(
            "http://user:pass@[::1]:8080/",
            ("http://[::1]:8080/", "user", "pass"),
            id="ipv6",
        ),
    ],
)
def test_strip_url_credentials(
    url: str,
    expected: tuple[str, str | None, str | None],
) -> None:
    assert strip_url_credentials(url) == expected


def test_convert_python_to_java_datetime_format_basic() -> None:
    assert strftime_to_simple_date_format("%Y-%m-%d") == "yyyy-MM-dd"
    assert strftime_to_simple_date_format("%H:%M:%S") == "HH:mm:ss"
    assert (
        strftime_to_simple_date_format("%Y-%m-%dT%H:%M:%S") == "yyyy-MM-dd'T'HH:mm:ss"
    )


def test_convert_python_to_java_datetime_format_with_unsupported_code() -> None:
    with pytest.raises(
        ValueError,
        match="Cannot convert locale-dependent Python format code `%c` to Java",
    ):
        strftime_to_simple_date_format("%c")


def test_convert_python_to_java_datetime_format_with_warning() -> None:
    with pytest.warns(
        UserWarning, match="The Java equivalent for `%U` is locale dependent."
    ):
        assert strftime_to_simple_date_format("%U") == "ww"


def test_convert_python_to_java_datetime_format_with_escape_characters() -> None:
    assert strftime_to_simple_date_format("'%Y-%m-%d'") == "''yyyy-MM-dd''"
    assert strftime_to_simple_date_format("%%Y") == "%'Y'"


def test_convert_python_to_java_datetime_format_with_single_quote() -> None:
    assert strftime_to_simple_date_format("%Y'%m'%d") == "yyyy''MM''dd"


def test_convert_python_to_java_datetime_format_with_utc_offset_with_colon() -> None:
    assert strftime_to_simple_date_format("%:z") == "XXX"
    assert (
        strftime_to_simple_date_format("%Y-%m-%dT%H:%M:%S%:z")
        == "yyyy-MM-dd'T'HH:mm:ssXXX"
    )


@pytest.mark.parametrize("python_format", ["%", "%Y-%m-%d%", "%:", "%Y%:"])
def test_convert_python_to_java_datetime_format_with_incomplete_code(
    python_format: str,
) -> None:
    with pytest.raises(ValueError, match="Incomplete Python format code"):
        strftime_to_simple_date_format(python_format)


class Args(NamedTuple):
    """
    Named tuple to hold the arguments passed to a function.
    """

    args: dict[str, Any]
    kwargs: dict[str, Any]
    variadic_args: list[Any]
    variadic_kwargs: dict[str, Any]


def no_annotations(a, b, c, d=b"d"):  # noqa: ANN001, ANN201  # type: ignore[reportUnknownArgumentType]
    return Args(
        args={"a": a, "b": b, "c": c, "d": d},
        kwargs={},
        variadic_args=[],
        variadic_kwargs={},
    )


def annotated(a: int, b: str, c: float, d: bytes = b"d") -> Args:
    return Args(
        args={"a": a, "b": b, "c": c, "d": d},
        kwargs={},
        variadic_args=[],
        variadic_kwargs={},
    )


def mixed(a: int, /, b: str, *, c: float, d: bytes = b"d") -> Args:
    return Args(
        args={"a": a, "b": b, "c": c, "d": d},
        kwargs={},
        variadic_args=[],
        variadic_kwargs={},
    )


def variadic_args(*args: Any) -> Args:  # noqa: ANN401
    return Args(
        args={},
        kwargs={},
        variadic_args=list(args),
        variadic_kwargs={},
    )


def variadic_kwargs(**kwargs: Any) -> Args:  # noqa: ANN401
    return Args(
        args={},
        kwargs=kwargs,
        variadic_args=[],
        variadic_kwargs={**kwargs},
    )


def variadic_args_kwargs(*args: Any, **kwargs: Any) -> Args:  # noqa: ANN401
    return Args(
        args={},
        kwargs=kwargs,
        variadic_args=list(args),
        variadic_kwargs={**kwargs},
    )


def mixed_variadic_args(a: int, *args: Any, d: bytes = b"d") -> Args:  # noqa: ANN401
    return Args(
        args={"a": a, "d": d},
        kwargs={},
        variadic_args=list(args),
        variadic_kwargs={},
    )


def mixed_variadic_kwargs(a: int, d: bytes = b"d", **kwargs: Any) -> Args:  # noqa: ANN401
    return Args(
        args={"a": a, "d": d},
        kwargs=kwargs,
        variadic_args=[],
        variadic_kwargs={**kwargs},
    )


def mixed_variadic_args_kwargs(
    a: int,
    *args: Any,  # noqa: ANN401
    d: bytes = b"d",
    **kwargs: Any,  # noqa: ANN401
) -> Args:
    return Args(
        args={"a": a, "d": d},
        kwargs=kwargs,
        variadic_args=list(args),
        variadic_kwargs={**kwargs},
    )


class Foo:  # noqa: D101
    def __init__(self) -> None:  # noqa: D107
        pass

    def __call__(self, a: int, b: str, c: float, d: bytes = b"d") -> Args:
        return Args(
            args={"a": a, "b": b, "c": c, "d": d},
            kwargs={},
            variadic_args=[],
            variadic_kwargs={},
        )

    def method(self, a: int, b: str, c: float, d: bytes = b"d") -> Args:
        return Args(
            args={"a": a, "b": b, "c": c, "d": d},
            kwargs={},
            variadic_args=[],
            variadic_kwargs={},
        )

    @classmethod
    def class_method(cls, a: int, b: str, c: float, d: bytes = b"d") -> Args:
        return Args(
            args={"a": a, "b": b, "c": c, "d": d},
            kwargs={},
            variadic_args=[],
            variadic_kwargs={},
        )

    @staticmethod
    def static_method(a: int, b: str, c: float, d: bytes = b"d") -> Args:
        return Args(
            args={"a": a, "b": b, "c": c, "d": d},
            kwargs={},
            variadic_args=[],
            variadic_kwargs={},
        )


@pytest.mark.parametrize(
    ("func", "args", "expected"),
    [
        (
            no_annotations,
            {"a": 1, "b": "b", "c": 3.14},
            Args({"a": 1, "b": "b", "c": 3.14, "d": b"d"}, {}, [], {}),
        ),
        (
            no_annotations,
            {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
            Args({"a": 1, "b": "b", "c": 3.14, "d": b"e"}, {}, [], {}),
        ),
        (
            annotated,
            {"a": 1, "b": "b", "c": 3.14},
            Args({"a": 1, "b": "b", "c": 3.14, "d": b"d"}, {}, [], {}),
        ),
        (
            annotated,
            {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
            Args({"a": 1, "b": "b", "c": 3.14, "d": b"e"}, {}, [], {}),
        ),
        (
            mixed,
            {"a": 1, "b": "b", "c": 3.14},
            Args({"a": 1, "b": "b", "c": 3.14, "d": b"d"}, {}, [], {}),
        ),
        (
            mixed,
            {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
            Args({"a": 1, "b": "b", "c": 3.14, "d": b"e"}, {}, [], {}),
        ),
        (
            variadic_args,
            {"a": 1, "b": "b", "c": 3.14},
            Args({}, {}, [1, "b", 3.14], {}),
        ),
        (
            variadic_args,
            {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
            Args({}, {}, [1, "b", 3.14, b"e"], {}),
        ),
        (
            variadic_kwargs,
            {"a": 1, "b": "b", "c": 3.14},
            Args({}, {"a": 1, "b": "b", "c": 3.14}, [], {"a": 1, "b": "b", "c": 3.14}),
        ),
        (
            variadic_kwargs,
            {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
            Args(
                {},
                {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
                [],
                {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
            ),
        ),
        (
            variadic_args_kwargs,
            {"a": 1, "b": "b", "c": 3.14},
            Args({}, {"a": 1, "b": "b", "c": 3.14}, [], {"a": 1, "b": "b", "c": 3.14}),
        ),
        (
            variadic_args_kwargs,
            {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
            Args(
                {},
                {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
                [],
                {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
            ),
        ),
        (
            mixed_variadic_args,
            {"a": 1, "b": "b", "c": 3.14},
            Args({"a": 1, "d": b"d"}, {}, ["b", 3.14], {}),
        ),
        (
            mixed_variadic_args,
            {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
            Args({"a": 1, "d": b"e"}, {}, ["b", 3.14], {}),
        ),
        (
            mixed_variadic_kwargs,
            {"a": 1, "b": "b", "c": 3.14},
            Args({"a": 1, "d": b"d"}, {"b": "b", "c": 3.14}, [], {"b": "b", "c": 3.14}),
        ),
        (
            mixed_variadic_kwargs,
            {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
            Args({"a": 1, "d": b"e"}, {"b": "b", "c": 3.14}, [], {"b": "b", "c": 3.14}),
        ),
        (
            mixed_variadic_args_kwargs,
            {"a": 1, "b": "b", "c": 3.14},
            Args({"a": 1, "d": b"d"}, {"b": "b", "c": 3.14}, [], {"b": "b", "c": 3.14}),
        ),
        (
            mixed_variadic_args_kwargs,
            {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
            Args({"a": 1, "d": b"e"}, {"b": "b", "c": 3.14}, [], {"b": "b", "c": 3.14}),
        ),
        (
            Foo(),
            {"a": 1, "b": "b", "c": 3.14},
            Args({"a": 1, "b": "b", "c": 3.14, "d": b"d"}, {}, [], {}),
        ),
        (
            Foo(),
            {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
            Args({"a": 1, "b": "b", "c": 3.14, "d": b"e"}, {}, [], {}),
        ),
        (
            Foo().class_method,
            {"a": 1, "b": "b", "c": 3.14},
            Args({"a": 1, "b": "b", "c": 3.14, "d": b"d"}, {}, [], {}),
        ),
        (
            Foo().class_method,
            {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
            Args({"a": 1, "b": "b", "c": 3.14, "d": b"e"}, {}, [], {}),
        ),
        (
            Foo().static_method,
            {"a": 1, "b": "b", "c": 3.14},
            Args({"a": 1, "b": "b", "c": 3.14, "d": b"d"}, {}, [], {}),
        ),
        (
            Foo().static_method,
            {"a": 1, "b": "b", "c": 3.14, "d": b"e"},
            Args({"a": 1, "b": "b", "c": 3.14, "d": b"e"}, {}, [], {}),
        ),
    ],  # type: ignore[reportUnknownArgumentType]
)
def test_apply_expected(
    func: Callable[..., Args],
    args: dict[str, Any],
    expected: Args,
) -> None:
    assert apply_args(func, args) == expected


class _AsyncFoo:
    async def __call__(self, a: int, b: int) -> int:
        await asyncio.sleep(0)
        return a + b


class _CustomAwaitable:
    def __init__(self, value: int) -> None:
        self._value = value

    def __await__(self) -> Generator[None, None, int]:
        if False:
            yield
        return self._value


def test_apply_args_async_variants() -> None:
    async def add(a: int, b: int) -> int:
        await asyncio.sleep(0)
        return a + b

    async def parallel_sum(x: int, y: int) -> int:
        first, second = await asyncio.gather(add(x, 1), add(y, 2))
        return first + second

    def returns_awaitable(value: int) -> _CustomAwaitable:
        return _CustomAwaitable(value * 2)

    assert apply_args(add, {"a": 1, "b": 2}) == 3
    assert apply_args(parallel_sum, {"x": 10, "y": 20}) == 33
    assert apply_args(partial(add, 10), {"b": 5}) == 15
    assert apply_args(_AsyncFoo(), {"a": 4, "b": 6}) == 10
    assert apply_args(returns_awaitable, {"value": 7}) == 14


def test_apply_args_async_exception() -> None:
    async def failing() -> None:
        await asyncio.sleep(0)
        msg = "boom"
        raise ValueError(msg)

    with pytest.raises(ValueError, match="boom"):
        apply_args(failing, {})


def test_apply_args_async_context_vars() -> None:
    counter: ContextVar[int] = ContextVar("counter", default=0)

    async def increment() -> int:
        counter.set(counter.get() + 1)
        await asyncio.sleep(0)
        return counter.get()

    token = counter.set(5)
    try:
        assert apply_args(increment, {}) == 6
        assert counter.get() == 5
    finally:
        counter.reset(token)


def test_apply_args_async_from_running_loop() -> None:
    request_id: ContextVar[str] = ContextVar("request_id")
    thread_results: list[str] = []

    async def handler() -> str:
        await asyncio.sleep(0)
        return request_id.get()

    async def main() -> None:
        token = request_id.set("direct")
        try:
            assert apply_args(handler, {}) == "direct"
        finally:
            request_id.reset(token)

        def in_thread() -> None:
            t_token = request_id.set("thread")
            try:
                thread_results.append(apply_args(handler, {}))
            finally:
                request_id.reset(t_token)

        thread = threading.Thread(target=in_thread)
        thread.start()
        thread.join()

    asyncio.run(main())
    assert thread_results == ["thread"]


@pytest.mark.parametrize("runtime", ["trio", "curio"])
def test_apply_args_runtime_dispatch(
    monkeypatch: pytest.MonkeyPatch,
    runtime: str,
) -> None:
    calls: list[str] = []
    active = False

    fake_mod = types.ModuleType(runtime)

    def fake_run(fn: Callable[[], Coroutine[object, object, object]]) -> object:
        calls.append(runtime)
        return asyncio.run(fn())

    def fake_helper() -> None:
        pass

    fake_helper.__module__ = f"{runtime}._timeouts"
    fake_mod.run = fake_run  # type: ignore[attr-defined]
    fake_mod.helper = fake_helper  # type: ignore[attr-defined]

    if runtime == "trio":
        lowlevel = types.ModuleType("trio.lowlevel")

        def current_task() -> object:
            if not active:
                raise RuntimeError
            return object()

        lowlevel.current_task = current_task  # type: ignore[attr-defined]
        fake_mod.lowlevel = lowlevel  # type: ignore[attr-defined]
    else:
        meta = types.ModuleType("curio.meta")
        meta.curio_running = lambda: active  # type: ignore[attr-defined]
        fake_mod.meta = meta  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, runtime, fake_mod)

    ns: dict[str, Any] = {runtime: fake_mod, "helper": fake_helper}
    exec(  # noqa: S102
        f"async def via_module():\n    _ = {runtime}\n    return 'ok-mod'\n"
        "async def via_symbol():\n    _ = helper\n    return 'ok-sym'\n",
        ns,
    )

    assert apply_args(ns["via_module"], {}) == "ok-mod"
    assert apply_args(ns["via_symbol"], {}) == "ok-sym"
    assert calls == [runtime, runtime]

    async def closure_helper() -> str:
        _ = fake_helper
        return "from-helper"

    async def recursive_caller(*, recurse: bool = False) -> str:
        if recurse:
            return await recursive_caller(recurse=False)
        return await closure_helper()

    assert apply_args(recursive_caller, {}) == "from-helper"
    assert calls == [runtime, runtime, runtime]

    async def plain() -> str:
        return "from-active-loop"

    active = True
    assert apply_args(plain, {}) == "from-active-loop"
    assert calls == [runtime, runtime, runtime, runtime]


def test_apply_args_missing_runtime_falls_back_to_asyncio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delitem(sys.modules, "trio", raising=False)

    class Obj:
        trio = "attribute"

    async def uses_trio_attr() -> str:
        await asyncio.sleep(0)
        return Obj().trio

    assert apply_args(uses_trio_attr, {}) == "attribute"


def test_apply_args_async_recursive_and_mock_helpers() -> None:
    mock_helper = AsyncMock(return_value="mocked")

    async def helper_a(*, recurse: bool = False) -> str:
        if recurse:
            return await helper_b()
        return await mock_helper()

    async def helper_b() -> str:
        return await helper_a(recurse=False)

    assert apply_args(helper_a, {"recurse": True}) == "mocked"
