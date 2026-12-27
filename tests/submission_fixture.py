"""Shared immutable inputs and independent persisted-history observations.

Support khufu.application.submission tests without using its query path.
"""

import contextlib
import sqlite3
import typing as typ

from khufu.application.ledger import append
from khufu.domain import ledger as m
from khufu.domain.submission import Manager, Request

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.ports.ledger import Ledger

ENV = m.Digest.of(b"preview")
MANAGER = Manager(ENV, 1000)
REQUEST = Request(
    m.Plan(m.Digest.of(b"frozen"), ENV), ("run", "create"), m.Digest.of(b"key")
)


def seed(store: Ledger) -> None:
    """Register one immutable plan without submitting it."""
    append(store, m.Environment(ENV), REQUEST.plan)


def snapshot(path: Path) -> tuple[str, ...]:
    """Take a complete logical snapshot using an independent reader.

    Returns
    -------
    tuple[str,...]
        DDL and all persisted rows.
    """
    with contextlib.closing(sqlite3.connect(path / "ledger.db")) as db:
        return tuple(db.iterdump())
