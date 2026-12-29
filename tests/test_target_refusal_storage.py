"""Verify attempt-bound refusal receipts with independent SQLite connections."""

import dataclasses as dc
import sqlite3
import typing as typ
from contextlib import closing

import pytest

from khufu.adapters import ledger_schema as schema
from khufu.adapters.ledger import ledger, read_ledger
from khufu.domain import ledger as m
from khufu.domain.supervision import Stop, Worker
from tests.ledger_refusal import require_refusal
from tests.submission_fixture import snapshot
from tests.test_creation_readiness import completed as completed
from tests.test_job_controls import queued as queued
from tests.test_job_controls import running as running

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_record(tmp_path: Path, running: Worker) -> None:
    """A later stop preserves classification until authorized detail removal."""
    job = running.attempt.job
    with ledger(tmp_path) as store:
        with pytest.raises(m.LedgerError, match="transaction"):
            store.save_target_refusal(running)
        with store.transaction():
            store.save_target_refusal(running)
        with pytest.raises(m.LedgerUniqueError), store.transaction():
            store.save_target_refusal(running)
        with store.transaction():
            store.save_worker(dc.replace(running, stop=Stop("exit-code", "6")))
    with read_ledger(tmp_path) as reader:
        assert reader.target_refusal(job) == running.attempt, "Lost refusal"
    with ledger(tmp_path) as store, store.transaction():
        store.discard(job)
    with read_ledger(tmp_path) as reader:
        assert reader.target_refusal(job) is None, "Refusal survived pruning"


@pytest.mark.parametrize(
    "change",
    [
        "DELETE FROM controls",
        "UPDATE controls SET environment=randomblob(32)",
        "UPDATE controls SET pruned=0",
        "UPDATE execution_modes SET mode=2",
        "UPDATE workers SET invocation=lower(hex(randomblob(16)))",
        "UPDATE workers SET finalized=1",
        "INSERT INTO workers SELECT job,2,NULL,0,0,NULL,NULL FROM workers",
    ],
)
def test_inconsistent_write(tmp_path: Path, running: Worker, change: str) -> None:
    """A missing control, stale worker or changed mode invalidates the write."""
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
        db.execute(change)
    before = snapshot(tmp_path)
    with (
        ledger(tmp_path) as store,
        pytest.raises(m.LedgerReferenceError),
        store.transaction(),
    ):
        store.save_target_refusal(running)
    assert snapshot(tmp_path) == before, "Refusal leaked"


@pytest.mark.parametrize(
    "change",
    [
        "DELETE FROM controls",
        "UPDATE controls SET environment=randomblob(32)",
        "DELETE FROM workers",
        "UPDATE target_refusals SET attempt=2",
        "UPDATE target_refusals SET invocation=lower(hex(randomblob(16)))",
        "INSERT INTO workers SELECT job,2,NULL,0,0,NULL,NULL FROM workers",
    ],
)
def test_inconsistent_read(tmp_path: Path, running: Worker, change: str) -> None:
    """A retained mismatch cannot become an ordinary failure."""
    with ledger(tmp_path) as store, store.transaction():
        store.save_target_refusal(running)
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
        db.execute(change)
    with read_ledger(tmp_path) as reader, pytest.raises(m.LedgerReferenceError):
        reader.target_refusal(running.attempt.job)


def test_upgrade_nine(tmp_path: Path, completed: m.Digest) -> None:
    """Reader refusal and migration rollback both preserve prior creation evidence."""
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db:
        db.executescript(
            "DROP TABLE local_refusals; DROP TABLE target_refusals; "
            "PRAGMA user_version=9;"
        )
    before = snapshot(tmp_path)
    require_refusal(tmp_path, "unsupported ledger settings", read_only=True)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(schema, "TARGET_REFUSALS", "invalid DDL")
        require_refusal(tmp_path, "migration v11 transaction failed")
    assert snapshot(tmp_path) == before, "Incomplete migration persisted"
    with ledger(tmp_path) as store:
        assert store.target_refusal(completed) is None, "Refusal invented"
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (11,), "Wrong schema"
        db.executescript(
            "DROP TABLE local_refusals; DROP TABLE target_refusals; "
            "PRAGMA user_version=9;"
        )
    assert snapshot(tmp_path) == before, "Existing data changed"


def test_invalid_owner(tmp_path: Path, running: Worker) -> None:
    """A missing invocation or a different job cannot borrow the verified claim."""
    other = dc.replace(running.attempt, job=m.Digest.of(b"other"))
    with ledger(tmp_path) as store:
        for actor in (Worker(running.attempt), Worker(other, running.invocation)):
            with pytest.raises(m.LedgerReferenceError), store.transaction():
                store.save_target_refusal(actor)
        assert store.target_refusal(running.attempt.job) is None, "Claim borrowed"


def test_unavailable_table(tmp_path: Path, running: Worker) -> None:
    """Translate SQLite failure without exposing the internal statement."""
    with ledger(tmp_path) as store:
        with closing(sqlite3.connect(tmp_path / "ledger.db")) as db:
            db.execute("DROP TABLE target_refusals")
        with pytest.raises(m.LedgerError, match=r"^target refusal read failed$"):
            store.target_refusal(running.attempt.job)
        with (
            pytest.raises(m.LedgerError, match=r"^ledger transaction failed$"),
            store.transaction(),
        ):
            store.save_target_refusal(running)


def test_stopped_owner(tmp_path: Path, running: Worker) -> None:
    """A finalized caller cannot borrow the persisted live claim."""
    owner = dc.replace(running, stop=Stop("exit-code", "6"))
    with ledger(tmp_path) as store:
        with pytest.raises(m.LedgerReferenceError), store.transaction():
            store.save_target_refusal(owner)
        assert store.target_refusal(running.attempt.job) is None, (
            "Stopped owner recorded"
        )
