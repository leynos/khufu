"""Protect diagnostics test failures from pytest local variable rendering."""

import base64
import contextlib
import typing as typ
import urllib.parse as urls

import pytest

if typ.TYPE_CHECKING:
    import collections.abc as cabc


@contextlib.contextmanager
def private_report(reason: str) -> cabc.Generator[None]:
    """Report only a fixed reason if a canary-bearing check raises.

    Yields
    ------
    None
        A scope for checks whose operands must stay out of tracebacks.

    Examples
    --------
    >>> with private_report("Worker refused input"):
    ...     assert True
    """
    # The assertion explanation or an exception message may also hold a
    # credential. Report outside the handler to avoid chaining either one.
    with contextlib.suppress(Exception):
        yield
        return
    pytest.fail(reason, pytrace=False)


def variants(secret: str) -> tuple[str, ...]:
    """Build the attack spellings independently of the serializer.

    Returns
    -------
    tuple[str, ...]
        Plain, quoted, mixed-case and base64 spellings.
    """
    return (
        urls.quote(secret, safe="").replace("%2F", "%2f"),
        urls.quote_plus(secret).replace("%2B", "%2b"),
        secret,
        urls.quote(secret, safe=""),
        urls.quote_plus(secret),
        base64.b64encode(secret.encode()).decode("ascii"),
    )


def check_safe(text: str, secret: str) -> None:
    """Fail without including the diagnostic or canary in pytest output."""
    if any(item in text for item in variants(secret)):
        pytest.fail("Credential reached diagnostic output", pytrace=False)
