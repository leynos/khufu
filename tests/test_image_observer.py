"""Prove that the image read-only witness detects real committed changes."""

import dataclasses as dc
import sqlite3
import typing as typ
from contextlib import closing

import pytest

from khufu.adapters.ledger import ledger, read_ledger
from khufu.domain.ledger import LedgerError
from tests import job_fixture as graph
from tests.image_fixture import OWNER, observe_reopen, start_worker

if typ.TYPE_CHECKING:
    from pathlib import Path


def _commit(writer: sqlite3.Connection) -> None:
    """Make the independent control visible to the observing connection."""
    writer.execute("INSERT INTO witness VALUES (2)")
    writer.commit()


def test_observer_commit_boundary(tmp_path: Path) -> None:
    """A rolled-back write is invisible, but a committed write must trip the guard."""
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as writer:
        writer.execute("CREATE TABLE witness (attempt INTEGER)")
        with observe_reopen(tmp_path):
            writer.execute("INSERT INTO witness VALUES (1)")
            writer.rollback()
        with (
            pytest.raises(AssertionError, match="Reopening changed the durable ledger"),
            observe_reopen(tmp_path),
        ):
            _commit(writer)
        rows = writer.execute("SELECT attempt FROM witness").fetchall()
        assert rows == [(2,)], "The independent writer did not commit the control"


def test_expired_image_reader(tmp_path: Path) -> None:
    """A closed connection cannot prove the absence of an image effect."""
    directory = tmp_path / "ledger"
    with ledger(directory) as store:
        start_worker(store)
    with observe_reopen(directory):
        with read_ledger(directory) as reader:
            history = reader.history(graph.JOB)
            assert history, "Worker never claimed the test job"
            receipt = reader.image_receipt(graph.JOB, graph.STEP, graph.FIRST.attempt)
            assert receipt is None, "Claiming the worker recorded an image"
        with pytest.raises(LedgerError, match=r"^image receipt query failed$"):
            reader.image_receipt(graph.JOB, graph.STEP, graph.FIRST.attempt)
        with pytest.raises(LedgerError, match=r"^ledger unavailable$"):
            reader.history(graph.JOB)
        with read_ledger(directory) as reopened:
            assert reopened.history(graph.JOB) == history, "Expired reader lost history"


def test_rejected_owner_replacement(tmp_path: Path) -> None:
    """Neither an unreserved write nor a stale invocation may replace ownership."""
    directory = tmp_path / "ledger"
    other = dc.replace(OWNER, invocation="b" * 32)
    with ledger(directory) as store:
        start_worker(store)
        history = store.history(graph.JOB)
        with pytest.raises(LedgerError, match=r"^worker transaction required$"):
            store.save_worker(other)
        with (
            pytest.raises(LedgerError, match=r"^conflicting worker record$"),
            store.transaction(),
        ):
            store.save_worker(other)
    with ledger(directory) as reopened:
        assert reopened.worker(graph.JOB) == OWNER, "Replaced image owner"
        assert reopened.history(graph.JOB) == history, "Replaced job history"
