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


def _history_cost(path: Path, attempts: int) -> int:
    """Count virtual machine work during one complete history read.

    Returns
    -------
    int
        SQLite progress callbacks per hundred instructions, excluding setup.
    """
    import dataclasses as dc

    from khufu.domain.ledger import Step

    expected: list[j.Change] = [j.State.RUNNING]
    with ledger(path) as writer:
        enqueue(writer)
        with writer.transaction():
            writer.record(JOB, j.State.RUNNING, None)
            for index in range(attempts):
                step = Digest.of(f"step-{index}".encode())
                attempt = Digest.of(f"attempt-{index}".encode())
                writer.insert(Step(step, JOB))
                intent = dc.replace(FIRST, step=step, attempt=attempt)
                outcome = j.Observation(step, attempt, j.Result.SUCCESS, step)
                for change in (intent, outcome):
                    event = j.effect_event(JOB, change)
                    writer.insert(event)
                    writer.record(JOB, change, event.event)
                    expected.append(change)
    calls = 0

    def count() -> int:
        """Observe execution without cancelling the statement.

        Returns
        -------
        int
            Zero keeps SQLite running.
        """
        nonlocal calls
        calls += 1
        return 0

    with read_ledger(path) as reader:
        queries: list[str] = []
        reader._db.set_trace_callback(queries.append)
        reader._db.set_progress_handler(count, 100)
        actual = reader.history(JOB)
    assert len(queries) == 1, "History and evidence must use one snapshot"
    assert actual == tuple(expected), "History lost or reordered changes"
    assert calls > 0, "Progress callback was not reached"
    return calls


def test_history_growth(tmp_path: Path) -> None:
    """Quadrupling history must not cause a scan per returned row."""
    small = _history_cost(tmp_path / "small", 16)
    large = _history_cost(tmp_path / "large", 64)
    assert large < 8 * small, "Legacy evidence rescanned for each history row"


def test_legacy_evidence_is_job_scoped(tmp_path: Path) -> None:
    """An unrelated job's unclassified event must not block valid replay."""
    from khufu.application.ledger import append
    from khufu.domain import ledger as m

    other = Digest.of(b"unclassified")
    env, plan = Digest.of(b"environment"), Digest.of(b"plan")
    with ledger(tmp_path) as writer:
        enqueue(writer)
        active = advance(writer, JOB, j.State.RUNNING)
        append(
            writer,
            m.Job(other, plan, env),
            m.Step(other, other),
            m.Event(other, other, m.EventKind.INTENT),
        )
    with read_ledger(tmp_path) as reader:
        assert recover(reader, JOB) == active, "Unrelated evidence blocked replay"
        with pytest.raises(LedgerError, match="unavailable job history"):
            recover(reader, other)
