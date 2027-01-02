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
            store.save_readiness(job, other)

        def replace_receipt() -> None:
            """Try to store a second identity after inserting its inventory."""
            with store.transaction():
                store.insert(m.Inventory(m.Digest.of(body), job.environment))
                store.save_readiness(job, other)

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
        service = creation.CreationWorker(store, EnvironmentLocks(tmp_path))
        with pytest.raises(m.LedgerReferenceError, match="invalid creation reference"):
            asyncio.run(service.complete(work, evidence))
        evidence.observe.assert_awaited_once_with(work.owner)
        assert snapshots == [snapshot(tmp_path)], "Recorded unauthorized completion"


def test_boolean_reply(tmp_path: Path) -> None:
    """A false reply is not a zero exit status and leaves the intent open."""
    with ledger(tmp_path) as store:
        owner = _claim(store, "running")
        work = creation.reconstruct(store, owner)
        child = mock.AsyncMock(return_value=False)
        service = creation.CreationWorker(store, EnvironmentLocks(tmp_path))
        with pytest.raises(jobs.TransitionError):
            asyncio.run(service.execute(work, child))
        child.assert_awaited_once_with(work.creation)
        run = recover(store, owner.attempt.job)
        assert run.state is jobs.State.RUNNING, "Settled an invalid reply"
        assert lifecycle.unresolved(run), "Lost the committed intent"
        assert len(store.events(owner.attempt.job)) == 1, "Spurious outcome"


def test_typed_readback(tmp_path: Path) -> None:
    """The port must return a verified identity and its inventory reference."""
    identity = _success(tmp_path)
    with ledger(tmp_path) as store:
        expected = readiness.read(store, identity)
        job = store.lookup(m.Job, identity)
        assert job is not None, "Missing finished job"
        with store.transaction():
            digest, restored = store.readiness_record(job)
        assert restored == expected, "Stored representation crossed the port"
        assert digest == m.Digest.of(identity_codec.encode(expected)), "Digest drift"
        changed = dc.replace(expected, container="f" * 64)
        body = identity_codec.encode(changed)
        assert changed != expected, "No substitution"
        with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
            replacement = db.execute("UPDATE readiness SET identity=?", (body,))
            assert replacement.rowcount == 1, "Missing receipt"
        before = snapshot(tmp_path)
        with pytest.raises(m.LedgerReferenceError), store.transaction():
            store.readiness_record(job)
        assert snapshot(tmp_path) == before, "Corrupt evidence repaired implicitly"


@pytest.mark.parametrize("foreign", [True, False])
def test_matching_digest(tmp_path: Path, *, foreign: bool) -> None:
    """A matching inventory digest cannot rescue invalid or foreign evidence."""
    identity = _success(tmp_path)
    with ledger(tmp_path) as store:
        target = readiness.read(store, identity)
        assert lifecycle.prune(store, identity), "Retained history could mask fault"
        assert readiness.read(store, identity) == target, "Missing retained identity"
        sibling = dc.replace(target.request, environment_id="sibling")
        body = identity_codec.encode(dc.replace(target, request=sibling))
        if foreign:
            assert identity_codec.decode(body).request == sibling, "Invalid sibling"
        else:
            body = identity_codec.encode(target) + b" "
        digest = m.Digest.of(body).value
        with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute(
                "INSERT INTO inventories SELECT ?,environment"
                " FROM readiness WHERE job=?",
                (digest, identity.value),
            )
            changed = db.execute(
                "UPDATE readiness SET identity=?,resource=? WHERE job=?",
                (body, digest, identity.value),
            )
            assert changed.rowcount == 1, "Missing replacement"
            assert not db.execute("PRAGMA foreign_key_check").fetchall(), "Bad binding"
        before = snapshot(tmp_path)
        with pytest.raises(m.LedgerReferenceError):
            readiness.read(store, identity)
        assert snapshot(tmp_path) == before, "Read changed retained records"
