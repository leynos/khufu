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


def pending_job(path: Path) -> m.Job:
    """Commit a fresh job, for example pending_job(state).

    Returns
    -------
    m.Job
        The actual submission identity after committing the receipt.
    """
    import pytest

    from khufu.adapters.ledger import ledger
    from khufu.application.submission import submit
    from khufu.domain.submission import Receipt

    with ledger(path) as store:
        seed(store)
        reply = submit(store, REQUEST, MANAGER, MANAGER)
        if not isinstance(reply, Receipt):
            pytest.fail("initial submission failed")
        return reply.job
