"""Verify that a checkout keeps its root when the caller's directory changes."""

import typing as typ
from pathlib import Path

from khufu.adapters.contract import Checkout
from khufu.application.contract import discover
from tests.test_contract_discovery import _checkout

if typ.TYPE_CHECKING:
    import pytest


def test_relative_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A relative root must be resolved at construction, not at each read."""
    relative = Path("consumer")
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    expected = discover(Checkout(_checkout(first / relative)))
    # Give the second directory a different valid application at the same
    # relative path, so a late resolution returns the wrong contract.
    decoy = discover(Checkout(_checkout(second / relative, "ghillie")))
    assert decoy != expected, "Decoy cannot reveal a late resolution"
    monkeypatch.chdir(first)
    checkout = Checkout(relative)
    assert discover(checkout) == expected, "Relative root found another checkout"
    monkeypatch.chdir(second)
    assert discover(checkout) == expected, "Root followed the caller's directory"
    monkeypatch.chdir(tmp_path)
    assert discover(checkout) == expected, "Root was lost with the directory"
