"""Shared assertions for ledger initialization failures."""

import typing as typ

import pytest

from khufu.adapters.ledger import ledger
from khufu.domain.ledger import LedgerError

if typ.TYPE_CHECKING:
    from pathlib import Path


def require_refusal(path: Path, reason: str) -> None:
    """Fail if SQLite reaches the body of a refused storage context."""
    with pytest.raises(LedgerError, match=reason), ledger(path):
        pytest.fail(f"Ledger opened despite {reason} refusal")
