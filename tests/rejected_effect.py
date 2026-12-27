"""Assert that a rejected mutation never opens the effect window."""

import typing as typ

import pytest

if typ.TYPE_CHECKING:
    from contextlib import AbstractContextManager


def assert_rejected(window: AbstractContextManager[object], reason: str) -> None:
    """Enter a candidate window and fail if its guard permits an effect."""
    with window:
        pytest.fail(reason)
