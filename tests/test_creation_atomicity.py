"""Creation admission and readiness failures across transaction boundaries."""

import asyncio
import dataclasses as dc
import sqlite3
import typing as typ
from contextlib import closing
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application import creation_job as creation
from khufu.application import lifecycle, readiness
from khufu.application.jobs import recover
from khufu.domain import identity_codec, jobs
from khufu.domain import ledger as m
from tests import test_creation_crash as crash
from tests import test_creation_readiness as views
from tests.submission_fixture import snapshot
from tests.test_creation_recovery import _claim
from tests.test_creation_scope import _success

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.domain import bootstrap as b


@pytest.mark.parametrize(
    "point", ["Inventory", "identity", "Event", "Observation", "State", "commit"]
)
def test_writer_exception(tmp_path: Path, point: str) -> None:
    """A caught writer fault permits another completion only before commit."""
    with ledger(tmp_path) as store:
        work = views._start(store)
    before = snapshot(tmp_path)
    job = work.owner.attempt.job
    stop = mock.Mock(side_effect=OSError("writer fault"))
    with mock.patch.object(crash, "os", mock.Mock(_exit=stop)):
        with pytest.raises(OSError, match="writer fault"):
            crash._crash(tmp_path, work, point)
        stop.assert_called_once_with(73)
    assert (tmp_path / "barrier").read_text() == point, "Wrong fault boundary"
    if point != "commit":
        assert snapshot(tmp_path) == before, "Writer failed to roll back"
        views._complete(tmp_path, work)
    committed = snapshot(tmp_path)
    with pytest.raises(jobs.TransitionError):
        views._complete(tmp_path, work)
    assert snapshot(tmp_path) == committed, "Second completion changed history"
    with ledger(tmp_path) as store:
        assert recover(store, job).state is jobs.State.SUCCEEDED, "No success"
        assert len(store.events(job)) == 2, "Duplicate outcome"
        assert readiness.read(store, job).request == work.creation, "Wrong request"


def test_duplicate_readiness(tmp_path: Path) -> None:
    """A duplicate receipt must abort even the earlier inventory insertion."""
    identity = _success(tmp_path)
    before = snapshot(tmp_path)
    with ledger(tmp_path) as store:
        job = store.lookup(m.Job, identity)
        assert job is not None, "Missing completed job"
        confirmed = readiness.read(store, identity)
        other = dc.replace(confirmed, container="e" * 64)
        body = identity_codec.encode(other)
        assert other != confirmed, "No replacement"
        with pytest.raises(m.LedgerError, match="creation transaction required"):
            store.save_readiness(job, body)

        def replace_receipt() -> None:
            """Try to store a second identity after inserting its inventory."""
            with store.transaction():
                store.insert(m.Inventory(m.Digest.of(body), job.environment))
                store.save_readiness(job, body)

        with pytest.raises(m.LedgerError, match="creation transaction failed"):
            replace_receipt()
        assert readiness.read(store, identity) == confirmed, "Replaced readiness"
    assert snapshot(tmp_path) == before, "Partial inventory persisted"


def test_missing_job(tmp_path: Path) -> None:
    """An unrelated job ID cannot read or authorize retention of a success."""
    identity = _success(tmp_path)
    absent = m.Digest.of(b"absent")
    before = snapshot(tmp_path)
    with ledger(tmp_path) as store:
        run = recover(store, identity)
        with pytest.raises(m.LedgerReferenceError):
            readiness.read(store, absent)
        with pytest.raises(m.LedgerReferenceError), store.transaction():
            readiness.before_prune(store, absent, run)
    assert snapshot(tmp_path) == before, "Unknown job changed retention"


def test_other_identity(tmp_path: Path) -> None:
    """An independently valid target cannot replace a retained identity."""
    job = _success(tmp_path)
    with ledger(tmp_path) as store:
        target = readiness.read(store, job)
    foreign = dc.replace(target, container="d" * 64)
    body = identity_codec.encode(foreign)
    assert identity_codec.decode(body) == foreign != target, "Invalid replacement"
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
        changed = db.execute(
            "UPDATE readiness SET identity=? WHERE job=?", (body, job.value)
        )
        assert changed.rowcount == 1, "Replacement missed"
    before = snapshot(tmp_path)
    with ledger(tmp_path) as store:
        with pytest.raises(m.LedgerReferenceError):
            readiness.read(store, job)
        with pytest.raises(m.LedgerReferenceError):
            lifecycle.prune(store, job)
    assert snapshot(tmp_path) == before, "Invalid receipt was hidden"


def test_late_control_loss(tmp_path: Path) -> None:
    """A control lost during observation invalidates a successful sample."""
    with ledger(tmp_path) as store:
        work = views._start(store)
        job = work.owner.attempt.job
        snapshots = []

        def remove_control(
            *_args: object,
        ) -> tuple[b.Origin, b.Observation, b.Observation]:
            """Drop the control on another connection after the first claim.

            Returns
            -------
            tuple
                Valid authenticated observations.
            """
            with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
                changed = db.execute("DELETE FROM controls WHERE job=?", (job.value,))
                assert changed.rowcount == 1, "Control absent"
            snapshots.append(snapshot(tmp_path))
            return views._ORIGIN, views._SAMPLE, views._SAMPLE

        evidence = mock.Mock(observe=mock.AsyncMock(side_effect=remove_control))
        with pytest.raises(m.LedgerReferenceError, match="invalid creation reference"):
            asyncio.run(
                creation.complete(store, EnvironmentLocks(tmp_path), work, evidence)
            )
        evidence.observe.assert_awaited_once_with(work.owner)
        assert snapshots == [snapshot(tmp_path)], "Recorded unauthorized completion"


def test_boolean_reply(tmp_path: Path) -> None:
    """A false reply is not a zero exit status and leaves the intent open."""
    with ledger(tmp_path) as store:
        owner = _claim(store, "running")
        work = creation.reconstruct(store, owner)
        child = mock.AsyncMock(return_value=False)
        with pytest.raises(jobs.TransitionError):
            asyncio.run(
                creation.execute(store, EnvironmentLocks(tmp_path), work, child)
            )
        child.assert_awaited_once_with(work.creation)
        run = recover(store, owner.attempt.job)
        assert run.state is jobs.State.RUNNING, "Settled an invalid reply"
        assert lifecycle.unresolved(run), "Lost the committed intent"
        assert len(store.events(owner.attempt.job)) == 1, "Spurious outcome"
