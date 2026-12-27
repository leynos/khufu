"""Verify the SQLite read boundary for job history and replay."""

import sqlite3
import typing as typ

import pytest

from khufu.adapters.ledger import ledger
from khufu.application.jobs import advance, recover
from khufu.domain import jobs as j
from khufu.domain.ledger import Digest, LedgerError
from tests.job_fixture import FIRST, JOB, enqueue

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_read_only(tmp_path: Path) -> None:
    """Neither successful nor refused reads may begin a writer transaction."""
    with ledger(tmp_path) as store:
        enqueue(store)
        advance(store, JOB, j.State.RUNNING)
        active = advance(store, JOB, FIRST)
        db = store._db
        assert not db.in_transaction, "Writer still active"
        before = db.total_changes
        statements: list[str] = []
        db.set_trace_callback(statements.append)
        assert recover(store, JOB) == active, "Replay lost the current attempt"
        assert store.history(JOB) == (j.State.RUNNING, FIRST), "Wrong history"
        missing = Digest.of(b"missing")
        with pytest.raises(LedgerError, match="unavailable job history"):
            store.history(missing)
        with pytest.raises(LedgerError, match="unavailable job history"):
            recover(store, missing)
        assert db.total_changes == before, "Query changed stored rows"
        assert not db.in_transaction, "Query left a transaction open"
        commands = {sql.split()[0].upper() for sql in statements}
        assert commands == {"SELECT"}, "Expected only read queries"


def test_read_failure(tmp_path: Path) -> None:
    """Deny a real history read and require the public ledger diagnostic."""
    denied: list[str] = []

    def authorize(action: int, table: str | None, *_details: str | None) -> int:
        """Block a history read after the job has been committed.

        Returns
        -------
        int
            An SQLite authorizer decision.
        """
        if action == sqlite3.SQLITE_READ and table == "job_history":
            denied.append(table)
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    with ledger(tmp_path) as writer:
        enqueue(writer)
        advance(writer, JOB, j.State.RUNNING)

    def read_denied() -> None:
        """Leave the ledger context through the SQLite failure."""
        with ledger(tmp_path) as store:
            store._db.set_authorizer(authorize)
            store.history(JOB)

    with pytest.raises(LedgerError, match=r"^ledger unavailable$"):
        read_denied()
    assert denied, "SQLite did not reach the protected read"
    with ledger(tmp_path) as reopened:
        assert reopened.history(JOB) == (j.State.RUNNING,), "Failed read lost state"
