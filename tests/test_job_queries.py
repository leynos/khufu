"""Verify the SQLite read boundary for job history and replay."""

import sqlite3
import typing as typ

import pytest

from khufu.adapters.ledger import ledger, read_ledger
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
    with read_ledger(tmp_path) as reader:
        db = reader._db
        assert not db.in_transaction, "Writer still active"
        before = db.total_changes
        statements: list[str] = []
        db.set_trace_callback(statements.append)
        assert recover(reader, JOB) == active, "Replay lost the current attempt"
        assert reader.history(JOB) == (j.State.RUNNING, FIRST), "Wrong history"
        missing = Digest.of(b"missing")
        with pytest.raises(LedgerError, match="unavailable job history"):
            reader.history(missing)
        with pytest.raises(LedgerError, match="unavailable job history"):
            recover(reader, missing)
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

    with read_ledger(tmp_path) as reader:
        reader._db.set_authorizer(authorize)
        with pytest.raises(LedgerError, match=r"^ledger unavailable$"):
            reader.history(JOB)
    assert denied, "SQLite did not reach the protected read"
    with read_ledger(tmp_path) as reopened:
        assert reopened.history(JOB) == (j.State.RUNNING,), "Failed read lost state"


def test_failed_history_insert(tmp_path: Path) -> None:
    """An adapter-owned foreign-key failure must roll back prior job changes."""
    missing = Digest.of(b"absent")
    with ledger(tmp_path) as writer:
        enqueue(writer)

        def record_orphan() -> None:
            """Try to append history for a valid job and then an absent one."""
            with writer.transaction():
                writer.record(JOB, j.State.RUNNING, None)
                writer.record(missing, j.State.RUNNING, None)

        with pytest.raises(LedgerError, match=r"^ledger transaction failed$"):
            record_orphan()
        assert not writer.history(JOB), "Failed batch left a partial history"
        advance(writer, JOB, j.State.RUNNING)
    with read_ledger(tmp_path) as reader:
        assert reader.history(JOB) == (j.State.RUNNING,), "Retry lost or duplicated"
