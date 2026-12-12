"""
Tests of pact._util functions.
"""

from __future__ import annotations

import asyncio
from contextvars import ContextVar
from functools import partial
from typing import TYPE_CHECKING, Any, NamedTuple, TypeVar

import pytest

from pact._util import (
    apply_args,
    strftime_to_simple_date_format,
    strip_url_credentials,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Generator

_R = TypeVar("_R")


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


def test_apply_args_async_default_runner_rejects_running_loop() -> None:
    async def handler() -> None:
        await asyncio.sleep(0)

    async def main() -> None:
        with pytest.raises(RuntimeError, match="running event loop"):
            apply_args(handler, {})

    asyncio.run(main())


def test_apply_args_custom_runner() -> None:
    calls: list[Callable[[], Awaitable[object]]] = []

    def runner(async_fn: Callable[[], Awaitable[_R]]) -> _R:
        calls.append(async_fn)

        async def main() -> _R:
            return await async_fn()

        return asyncio.run(main())

    async def add(a: int, b: int) -> int:
        await asyncio.sleep(0)
        return a + b

    assert apply_args(add, {"a": 1, "b": 2}, runner=runner) == 3
    assert len(calls) == 1


def test_apply_args_sync_ignores_runner() -> None:
    def runner(_async_fn: Callable[[], Awaitable[_R]]) -> _R:
        msg = "runner must not be called for a sync function"
        raise AssertionError(msg)

    def add(a: int, b: int) -> int:
        return a + b

    assert apply_args(add, {"a": 1, "b": 2}, runner=runner) == 3


def test_apply_args_trio_runner() -> None:
    trio = pytest.importorskip("trio")
    request_id: ContextVar[str] = ContextVar("request_id")

    async def setup(a: int, b: int) -> list[int]:
        results: list[int] = []

        async def append(value: int) -> None:
            await trio.sleep(0)
            results.append(value)

        async with trio.open_nursery() as nursery:
            nursery.start_soon(append, a)
            nursery.start_soon(append, b)
        assert request_id.get() == "outer"
        return sorted(results)

    token = request_id.set("outer")
    try:
        assert apply_args(setup, {"a": 2, "b": 1}, runner=trio.run) == [1, 2]
    finally:
        request_id.reset(token)
