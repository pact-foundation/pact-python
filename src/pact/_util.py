"""
Utility functions for Pact.

This module defines a number of utility functions that are used in specific
contexts within the Pact library. These functions are not intended to be
used directly by consumers of the library and as such, may change without
notice.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import socket
import sys
import warnings
from functools import partial
from inspect import Parameter, _ParameterKind
from typing import TYPE_CHECKING, TypeVar, cast, overload
from urllib.parse import unquote, urlsplit, urlunsplit

from pact.__version__ import __version__
from pact._url import DEFAULT_PORTS

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

    from pact.types import AsyncRunner

logger = logging.getLogger(__name__)


def strip_url_credentials(url: str) -> tuple[str, str | None, str | None]:
    """
    Remove the username and password from a URL.

    The host is lowercased, and an explicit port 80 for `http` or 443 for
    `https` is dropped. The path and query pass through unencoded.

    Args:
        url:
            The URL, which may contain credentials.

    Returns:
        The URL without credentials, followed by the percent-decoded username
        and password, each `None` if absent.
    """
    parts = urlsplit(url)
    username = unquote(parts.username) if parts.username else None
    password = unquote(parts.password) if parts.password else None

    netloc = parts.hostname or ""
    if ":" in netloc:
        netloc = f"[{netloc}]"
    if parts.port is not None and parts.port != DEFAULT_PORTS.get(parts.scheme):
        netloc = f"{netloc}:{parts.port}"

    return urlunsplit(parts._replace(netloc=netloc)), username, password


def user_agent() -> str:
    """
    Build the `User-Agent` header value for outbound HTTP requests.

    Returns a string of the form
    `pact-python/{version} requests/{requests_version} python/{py_version}`.

    Returns:
        The formatted `User-Agent` string.
    """
    # Deferred as `importlib.metadata` is slow to import and rarely needed.
    from importlib.metadata import PackageNotFoundError, version  # noqa: PLC0415

    try:
        requests_ver = version("requests")
    except PackageNotFoundError:
        requests_ver = "unknown"

    py_ver = "{}.{}.{}".format(*sys.version_info[:3])
    return f"pact-python/{__version__} requests/{requests_ver} python/{py_ver}"


_PYTHON_FORMAT_TO_JAVA_DATETIME = {
    "a": "EEE",
    "A": "EEEE",
    "b": "MMM",
    "B": "MMMM",
    # c is locale dependent, so we can't convert it directly.
    "d": "dd",
    "f": "SSSSSS",
    "G": "YYYY",
    "H": "HH",
    "I": "hh",
    "j": "DDD",
    "m": "MM",
    "M": "mm",
    "p": "a",
    "S": "ss",
    "u": "u",
    "U": "ww",
    "V": "ww",
    # w is 0-indexed in Python, but 1-indexed in Java.
    "W": "ww",
    # x is locale dependent, so we can't convert it directly.
    # X is locale dependent, so we can't convert it directly.
    "y": "yy",
    "Y": "yyyy",
    "z": "Z",
    "Z": "z",
    "%": "%",
    ":z": "XXX",
}

_T = TypeVar("_T")


def strftime_to_simple_date_format(python_format: str) -> str:
    """
    Convert a Python datetime format string to Java SimpleDateFormat format.

    Python uses [`strftime`
    codes](https://docs.python.org/3/library/datetime.html#strftime-and-strptime-format-codes)
    which are ultimately based on the C `strftime` function. Java uses
    [`SimpleDateFormat`
    codes](https://docs.oracle.com/javase/8/docs/api/java/text/SimpleDateFormat.html)
    which generally have corresponding codes, but with some differences.

    Note that this function strictly supports codes explicitly defined in the
    Python documentation. Locale-dependent codes are not supported, and codes
    supported by the underlying C library but not Python are not supported. For
    examples, `%c`, `%x`, and `%X` are not supported as they are locale
    dependent, and `%D` is not supported as it is not part of the Python
    documentation (even though it may be supported by the underlying C and
    therefore work in some Python implementations).

    Args:
        python_format:
            The Python datetime format string to convert.

    Returns:
        The equivalent Java SimpleDateFormat format string.
    """
    idx = 0
    result: str = ""
    escaped = False

    while idx < len(python_format):
        c = python_format[idx]
        idx += 1

        if c == "%":
            # Format codes are two characters long, or three characters for
            # `%:z`. Consume the remaining characters of the code.
            code_len = 2 if python_format[idx : idx + 1] == ":" else 1
            c = python_format[idx : idx + code_len]
            idx += code_len
            if len(c) < code_len:
                msg = (
                    f"Incomplete Python format code `%{c}` at end of "
                    f"format string {python_format!r}"
                )
                raise ValueError(msg)
            if escaped:
                result += "'"
                escaped = False
            result += format_code_to_java_format(c)
            continue

        if c == "'":
            # In Java, single quotes are used to escape characters.
            # To insert a single quote, we need to insert two single quotes.
            # It doesn't matter if we're in an escape sequence or not, as
            # Java treats them the same.
            result += "''"
            continue

        if not escaped and c.isalpha():
            result += "'"
            escaped = True
        result += c

    if escaped:
        result += "'"
    return result


def format_code_to_java_format(code: str) -> str:
    """
    Convert a single Python format code to a Java SimpleDateFormat format.

    Args:
        code:
            The Python format code to convert, without the leading `%`. This
            will typically be a single character, but may be two characters for
            some codes.

    Returns:
        The equivalent Java SimpleDateFormat format string.

    Raises:
        ValueError:
            If the code is locale-dependent or unsupported.
    """
    if code in ["U", "V", "W"]:
        warnings.warn(
            f"The Java equivalent for `%{code}` is locale dependent.",
            stacklevel=3,
        )

    # The following are locale-dependent, and aren't directly convertible.
    if code in ["c", "x", "X"]:
        msg = f"Cannot convert locale-dependent Python format code `%{code}` to Java"
        raise ValueError(msg)

    # The following codes simply do not have a direct equivalent in Java.
    if code == "w":
        msg = f"Python format code `%{code}` is not supported in Java"
        raise ValueError(msg)

    if code in _PYTHON_FORMAT_TO_JAVA_DATETIME:
        return _PYTHON_FORMAT_TO_JAVA_DATETIME[code]

    msg = f"Unsupported Python format code `%{code}`"
    raise ValueError(msg)


def find_free_port() -> int:
    """
    Find a free port.

    This is used to find a free port to host the API on when running locally. It
    is allocated, and then released immediately so that it can be used by the
    API.

    Returns:
        The port number.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("", 0))
        return s.getsockname()[1]


@overload
def apply_args(
    f: Callable[..., Awaitable[_T]],
    args: Mapping[str, object],
    *,
    runner: AsyncRunner | None = None,
) -> _T: ...


@overload
def apply_args(
    f: Callable[..., _T | Awaitable[_T]],
    args: Mapping[str, object],
    *,
    runner: AsyncRunner | None = None,
) -> _T: ...


def apply_args(  # noqa: C901
    f: Callable[..., _T | Awaitable[_T]],
    args: Mapping[str, object],
    *,
    runner: AsyncRunner | None = None,
) -> _T:
    """
    Apply arguments to a function.

    This function passes through the arguments to the function, doing so
    intelligently by performing runtime introspection to determine whether
    it is possible to pass arguments by name, and falling back to positional
    arguments if not.

    If the function returns an awaitable, it is run to completion by `runner`
    and the awaited value is returned.

    Args:
        f:
            The function to apply the arguments to.

        args:
            The arguments to apply. The dictionary is ordered such that, if an
            argument cannot be passed by name, it will be passed by position
            as per the order of the keys in the dictionary.

        runner:
            The [`AsyncRunner`][pact.types.AsyncRunner] used when `f` returns
            an awaitable. Defaults to a fresh `asyncio` event loop per call.

    Returns:
        The result of the function.
    """
    signature = inspect.signature(f)
    f_name = (
        f.__qualname__
        if hasattr(f, "__qualname__")
        else f"{type(f).__module__}.{type(f).__name__}"
    )
    args = dict(args)

    # If the signature has a `*args` parameter, then parameters which appear as
    # positional-or-keyword must be passed as positional arguments.
    if any(
        param.kind == Parameter.VAR_POSITIONAL
        for param in signature.parameters.values()
    ):
        positional_match: list[_ParameterKind] = [
            Parameter.POSITIONAL_ONLY,
            Parameter.POSITIONAL_OR_KEYWORD,
        ]
        keyword_match: list[_ParameterKind] = [Parameter.KEYWORD_ONLY]
    else:
        positional_match = [Parameter.POSITIONAL_ONLY]
        keyword_match = [Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY]

    # First, we inspect the keyword arguments and try and pass in some arguments
    # by currying them in.
    for param in signature.parameters.values():
        if param.name not in args:
            # If a parameter is not known, we will ignore it.
            #
            # If the ignored parameter doesn't have a default value, it will
            # result in a exception, but we will also warn the user here.
            if param.default == Parameter.empty and param.kind not in [
                Parameter.VAR_POSITIONAL,
                Parameter.VAR_KEYWORD,
            ]:
                msg = (
                    f"Function {f_name} appears to have required "
                    f"parameter '{param.name}' that will not be passed"
                )
                warnings.warn(msg, stacklevel=2)

            continue

        if param.kind in positional_match:
            # We iterate through the parameters in order that they are defined,
            # making it fine to pass them in by position one at a time.
            f = partial(f, args[param.name])
            del args[param.name]

        if param.kind in keyword_match:
            f = partial(f, **{param.name: args[param.name]})
            del args[param.name]
            continue

    # At this stage, we have checked all arguments. If we have any arguments
    # remaining, we will try and pass them through variadic arguments if the
    # function accepts them.
    if args:
        if Parameter.VAR_KEYWORD in [
            param.kind for param in signature.parameters.values()
        ]:
            f = partial(f, **args)
            args.clear()
        elif Parameter.VAR_POSITIONAL in [
            param.kind for param in signature.parameters.values()
        ]:
            f = partial(f, *args.values())
            args.clear()
        else:
            logger.debug(
                "Function %s was called with remaining arguments: %s. "
                "This is not necessarily a bug; whether extra arguments are "
                "acceptable depends on the function's signature and intended usage.",
                f_name,
                list(args.keys()),
                extra={
                    "function_name": f_name,
                    "remaining_args": list(args.keys()),
                },
            )

    try:
        return _resolve(f(), runner or _asyncio_runner)
    except Exception:
        logger.exception("Error occurred while calling function %s", f_name)
        raise


def _asyncio_runner(async_fn: Callable[[], Awaitable[_T]]) -> _T:
    """
    Run `async_fn` on a fresh `asyncio` event loop.

    Args:
        async_fn:
            The async function to run.

    Returns:
        The value returned by `async_fn`.
    """

    async def _main() -> _T:
        return await async_fn()

    main = _main()
    try:
        return asyncio.run(main)
    finally:
        # `asyncio.run` raises without consuming the coroutine when a loop is
        # already running; closing it avoids a "never awaited" warning.
        main.close()


def _resolve(result: _T | Awaitable[_T], runner: AsyncRunner) -> _T:
    """
    Return `result`, first running it to completion if it is awaitable.

    Runners such as `trio.run` call a function which must return a coroutine,
    so the awaitable is wrapped in one regardless of its concrete type.

    Args:
        result:
            The value returned by a handler.

        runner:
            The runner to execute an awaitable result with.

    Returns:
        The result, awaited if necessary.
    """
    if not inspect.isawaitable(result):
        return cast("_T", result)

    async def _await() -> _T:
        return await result

    try:
        return runner(_await)
    finally:
        # A runner that fails before awaiting would otherwise leave the
        # handler's coroutine unawaited. Closing a finished coroutine is a
        # no-op.
        if inspect.iscoroutine(result):
            result.close()
