"""Preserve version 1 identities during the typed history migration."""

import contextlib
import sqlite3
import typing as typ

import pytest

from khufu.adapters import job_history
from khufu.adapters.ledger import ledger
from khufu.adapters.ledger_schema import ARTEFACT_INDEX, CURRENT_VERSION, TABLES
from khufu.application.jobs import recover
from khufu.application.ledger import append
from khufu.domain import ledger as m
from khufu.domain.jobs import State
from tests.job_fixture import JOB, STEP
from tests.ledger_refusal import require_refusal

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_v1_upgrade(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Roll back failed DDL before reopening a pre-existing job."""
    path = tmp_path / "ledger.db"
    path.touch(mode=0o600)
    env, plan = m.Digest.of(b"env"), m.Digest.of(b"plan")
    with contextlib.closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        for table in TABLES.values():
            db.execute(table.ddl())
        db.execute("INSERT INTO environments VALUES (?)", (env.value,))
        db.execute("INSERT INTO plans VALUES (?,?)", (plan.value, env.value))
        db.execute(
            "INSERT INTO jobs VALUES (?,?,?)", (JOB.value, plan.value, env.value)
        )
        db.execute("PRAGMA user_version=1")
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
    with ledger(tmp_path) as store:
        assert store.lookup(m.Job, JOB) == m.Job(JOB, plan, env), (
            "Old references changed"
        )
        assert recover(store, JOB).state is State.QUEUED, "Unexpected initial state"
        append(
            store,
            m.Step(STEP, JOB),
            m.Event(m.Digest.of(b"legacy"), STEP, m.EventKind.INTENT),
        )
        with pytest.raises(m.LedgerError, match="unavailable job history"):
            recover(store, JOB)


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
