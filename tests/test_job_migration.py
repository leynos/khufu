"""Preserve version 1 identities during the typed history migration."""

import contextlib
import sqlite3
import typing as typ
from unittest import mock

import pytest

from khufu.adapters import job_history, ledger_schema
from khufu.adapters import ledger as adapter
from khufu.adapters.ledger import ledger, read_ledger
from khufu.adapters.ledger_schema import ARTEFACT_INDEX, CURRENT_VERSION, TABLES
from khufu.application.jobs import advance, recover
from khufu.domain import ledger as m
from khufu.domain.jobs import State, TransitionError
from tests.job_fixture import JOB, STEP, enqueue
from tests.ledger_refusal import require_refusal

if typ.TYPE_CHECKING:
    from pathlib import Path


_ENV = m.Digest.of(b"env")
_PLAN = m.Digest.of(b"plan")
_EMPTY = m.Digest.of(b"queued")
_EVENT = m.Digest.of(b"legacy")
_OBJECT = m.Digest.of(b"evidence")
_EXTENSION = (job_history.HISTORY, job_history.INDEX)


def _legacy(path: Path, *, complete: bool = True) -> None:
    """Build the predecessor directly with both evidenced and untouched jobs."""
    path.touch(mode=0o600)
    with contextlib.closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA foreign_keys=ON")
        for table in TABLES.values():
            db.execute(table.ddl())
        db.execute("INSERT INTO environments VALUES (?)", (_ENV.value,))
        db.execute("INSERT INTO plans VALUES (?,?)", (_PLAN.value, _ENV.value))
        for job in (JOB, _EMPTY):
            db.execute(
                "INSERT INTO jobs VALUES (?,?,?)", (job.value, _PLAN.value, _ENV.value)
            )
        db.execute("INSERT INTO steps VALUES (?,?)", (STEP.value, JOB.value))
        db.execute("INSERT INTO events VALUES (1,?,?,1)", (_EVENT.value, STEP.value))
        db.execute("INSERT INTO artefacts VALUES (?,?)", (_OBJECT.value, _EVENT.value))
        if complete:
            db.execute(ARTEFACT_INDEX)
        db.execute("PRAGMA user_version=1")


def test_v1_upgrade(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Roll back failed DDL before reopening a pre-existing job."""
    path = tmp_path / "ledger.db"
    _legacy(path, complete=False)
    # Reject an incomplete predecessor before adding any history objects.
    _unchanged_on_refusal(path, "unsupported ledger schema")
    require_refusal(tmp_path, "unsupported ledger schema")
    with contextlib.closing(sqlite3.connect(path)) as db, db:
        db.execute(ARTEFACT_INDEX)
    _unchanged_on_refusal(path, "unsupported ledger settings")
    with monkeypatch.context() as patch:
        patch.setattr(job_history, "INDEX", "invalid DDL")
        require_refusal(
            path.parent, f"^ledger migration v{CURRENT_VERSION} transaction failed$"
        )
    with contextlib.closing(sqlite3.connect(path)) as db:
        assert db.execute("pragma user_version").fetchone() == (1,), "Migration leaked"
        assert not db.execute(
            "select 1 from sqlite_schema where name='job_history'"
        ).fetchall(), "Partial migration"
    with ledger(tmp_path), read_ledger(tmp_path) as store:
        assert store.lookup(m.Job, JOB) == m.Job(JOB, _PLAN, _ENV), (
            "Old references changed"
        )
        assert store.steps(JOB) == (m.Step(STEP, JOB),), "Step link lost"
        assert store.events(JOB) == (m.Event(_EVENT, STEP, m.EventKind.INTENT),), (
            "Event lost"
        )
        assert store.artefacts(_EVENT) == (m.Artefact(_OBJECT, _EVENT),), (
            "Artefact lost"
        )
        with pytest.raises(m.LedgerError, match="unavailable job history"):
            recover(store, JOB)
        assert recover(store, _EMPTY).state is State.QUEUED, "Unexpected initial state"


def test_reader_rejects_missing_index(tmp_path: Path) -> None:
    """Readers require the exact history extension without repairing it."""
    path = tmp_path / "ledger.db"
    with ledger(tmp_path), contextlib.closing(sqlite3.connect(path)) as db:
        db.execute("DROP INDEX job_sequence")
    _unchanged_on_refusal(path, "unsupported ledger schema")


def _unchanged_on_refusal(path: Path, reason: str) -> None:
    """Compare the complete database before and after a refused read."""
    before = path.read_bytes()
    require_refusal(path.parent, reason, read_only=True)
    assert path.read_bytes() == before, "Reader altered the schema"


@pytest.mark.parametrize("role", ["reader", "writer"])
def test_snapshot(tmp_path: Path, role: str) -> None:
    """Commit a competing upgrade between the actual schema reads in WAL."""
    path = tmp_path / "ledger.db"
    _legacy(path)
    schedule: list[str] = []

    def interleave(statement: str) -> None:
        """Run the rival only after the version has been read."""
        if statement == "PRAGMA user_version" and not schedule:
            schedule.append("version")
        if "FROM sqlite_schema" in statement and schedule == ["version"]:
            schedule.append("declarations")
            with ledger(tmp_path):
                pass
            with contextlib.closing(sqlite3.connect(path)) as check:
                version = check.execute("PRAGMA user_version").fetchone()[0]
            schedule.append(f"committed {version}")

    def verify(db: sqlite3.Connection, extension: tuple[str, ...]) -> int:
        """Instrument only the first opener, preserving actual verification.

        Returns
        -------
        int
            The version visible to the instrumented statement pair.
        """
        if not schedule:
            db.set_trace_callback(interleave)
        return ledger_schema.verify(db, extension)

    with mock.patch.object(adapter, "verify", verify):
        if role == "reader":
            require_refusal(tmp_path, "^unsupported ledger settings$", read_only=True)
        else:
            with ledger(tmp_path) as writer:
                assert writer.steps(JOB) == (m.Step(STEP, JOB),), "Wrong writer view"
    assert schedule == ["version", "declarations", f"committed {CURRENT_VERSION}"], (
        "Rival did not migrate"
    )
    with read_ledger(tmp_path) as reader:
        assert reader.steps(JOB) == (m.Step(STEP, JOB),), "Missing fresh observation"


@pytest.mark.parametrize("broken", [False, True])
def test_borrowed(tmp_path: Path, *, broken: bool) -> None:
    """Preserve caller data and transaction ownership on either exit."""
    path = tmp_path / "ledger.db"
    _legacy(path)
    with contextlib.closing(sqlite3.connect(path, isolation_level=None)) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT INTO environments VALUES (?)", (_OBJECT.value,))
        if broken:
            db.execute("DROP INDEX artefacts_by_event")
            with pytest.raises(m.LedgerError, match="unsupported ledger schema"):
                ledger_schema.verify(db, _EXTENSION)
        else:
            assert ledger_schema.verify(db, _EXTENSION) == 1, "Wrong version"
        assert db.in_transaction, "Released caller transaction"
        assert db.execute("SELECT COUNT(*) FROM environments").fetchone() == (2,), (
            "Lost sentinel"
        )
        db.rollback()
        assert db.execute("SELECT COUNT(*) FROM environments").fetchone() == (1,), (
            "Committed caller data"
        )


def test_competing_writers(tmp_path: Path) -> None:
    """An identical transition commits immediately before writer reservation."""
    with ledger(tmp_path) as first, ledger(tmp_path) as second:
        enqueue(first)
        reserve = second.transaction

        def interleave() -> contextlib.AbstractContextManager[None]:
            """Commit the winning edge before the other writer obtains its lock.

            Returns
            -------
            contextlib.AbstractContextManager[None]
                Real transaction for the competing operation.
            """
            advance(first, JOB, State.RUNNING)
            return reserve()

        with (
            mock.patch.object(second, "transaction", interleave),
            pytest.raises(TransitionError, match="illegal_transition"),
        ):
            advance(second, JOB, State.RUNNING)
    with read_ledger(tmp_path) as reader:
        assert reader.history(JOB) == (State.RUNNING,), "Stale edge persisted"
        assert recover(reader, JOB).state is State.RUNNING, "Winner lost"


def test_rollback_contention(tmp_path: Path) -> None:
    """A rollback journal cannot change to WAL while verification holds a lock."""
    path = tmp_path / "ledger.db"
    _legacy(path)
    errors = []
    with contextlib.closing(sqlite3.connect(path, isolation_level=None)) as db:
        assert db.execute("PRAGMA journal_mode=DELETE").fetchone() == ("delete",), (
            "Unexpected mode"
        )

        def change_mode(statement: str) -> None:
            """Try a normal writer open before the declarations are read."""
            if "FROM sqlite_schema" in statement:
                try:
                    with ledger(tmp_path):
                        pass
                except m.LedgerError as error:
                    errors.append(str(error))

        db.set_trace_callback(change_mode)
        assert ledger_schema.verify(db, _EXTENSION) == 1, "Snapshot changed"
        assert not db.in_transaction, "Read lock leaked"
        assert errors == ["ledger busy"], "Unclassified mode change"
        db.set_trace_callback(None)
        db.execute("DROP INDEX artefacts_by_event")
        with pytest.raises(m.LedgerError, match="unsupported ledger schema"):
            ledger_schema.verify(db, _EXTENSION)
        assert not db.in_transaction, "Failed verification left a read lock"
        db.execute(ARTEFACT_INDEX)
    with ledger(tmp_path) as writer:
        assert writer.steps(JOB) == (m.Step(STEP, JOB),), "Retry failed"
