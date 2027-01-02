"""Creation admission validates durable identity independently of dispatch."""

import asyncio
import dataclasses as dc
import sqlite3
import typing as typ
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application import creation_job as creation
from khufu.application import lifecycle, submission
from khufu.application.jobs import advance, recover
from khufu.application.ledger import append
from khufu.domain import jobs
from khufu.domain import ledger as m
from khufu.domain.submission import Manager, Receipt, Refusal
from tests.submission_fixture import snapshot
from tests.test_creation_recovery import _KEY, _LOST, _claim, _launch
from tests.test_environment_create import _request

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.ports.supervision import CreationStore

_MANAGER = Manager(creation.request(_request(), _KEY).plan.environment, 1000)


def _submit(store: CreationStore, key: m.Digest = _KEY) -> Receipt:
    """Reserve verified inputs through the internal admission service.

    Returns
    -------
    Receipt
        Either the original or a replayed reservation.
    """
    receipt = creation.submit(
        store, creation.Candidate(_request(), key), _MANAGER, _MANAGER
    )
    assert isinstance(receipt, Receipt), "Missing creation receipt"
    return receipt


def test_atomic_admission(tmp_path: Path) -> None:
    """Manager rejection and a late plan failure both leave zero rows."""
    with ledger(tmp_path) as store:
        before = snapshot(tmp_path)
        refused = creation.submit(
            store, creation.Candidate(_request(), _KEY), _MANAGER, None
        )
        assert refused is Refusal.USER_MANAGER_UNAVAILABLE, "Accepted absent manager"
        with mock.patch.object(
            store, "reserve_submission", return_value=None
        ) as reserve:
            result = creation.submit(
                store, creation.Candidate(_request(), _KEY), _MANAGER, _MANAGER
            )
        reserve.assert_called_once()
        assert result is Refusal.LEDGER_BROKEN_REFERENCE, "Lost late failure"
        assert snapshot(tmp_path) == before, "Partial reservation"


def test_competing_submitters(tmp_path: Path) -> None:
    """Two independent writers must observe the same durable receipt."""
    with ledger(tmp_path):
        pass
    barrier = Barrier(2, timeout=5)

    def contender() -> Receipt:
        """Synchronize after opening two independent writers.

        Returns
        -------
        Receipt
            A committed creation or replay.
        """
        with ledger(tmp_path) as store:
            barrier.wait()
            return _submit(store)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = [pool.submit(contender) for _ in range(2)]
        a, b = first.result(), second.result()
    assert a.job == b.job, "Split admission"
    assert a.created != b.created, "No unique winner"
    with ledger(tmp_path) as reader:
        assert reader.job_ids() == (a.job.job,), "Extra reservation"


@pytest.mark.parametrize("conflict", [True, False])
def test_predecessor(tmp_path: Path, *, conflict: bool) -> None:
    """Never backfill a legacy mapping or change a conflicting plan."""
    request = creation.request(_request(), _KEY)
    if conflict:
        request = dc.replace(
            request, plan=dc.replace(request.plan, plan=m.Digest.of(b"other"))
        )
    with ledger(tmp_path) as store:
        append(store, m.Environment(_MANAGER.environment), request.plan)
        old = submission.submit(store, request, _MANAGER, _MANAGER)
        assert isinstance(old, Receipt), "Legacy fixture missing"
        before = snapshot(tmp_path)
        result = creation.submit(
            store, creation.Candidate(_request(), _KEY), _MANAGER, _MANAGER
        )
        expected = (
            Refusal.IDEMPOTENCY_CONFLICT
            if conflict
            else Refusal.LEDGER_BROKEN_REFERENCE
        )
        assert result is expected, "Wrong predecessor decision"
        assert snapshot(tmp_path) == before, "Wrote legacy request"


def test_resume_keys(tmp_path: Path) -> None:
    """Validated lifecycle aliases preserve the original receipt and claim."""
    with ledger(tmp_path) as store:
        owner = _claim(store, "running")
        job = _submit(store).job
        for state in (jobs.State.RUNNING, jobs.State.SUCCEEDED):
            for key in (b"resume1", b"resume2"):
                assert lifecycle.resume(store, job, key=m.Digest.of(key)) is state, (
                    "Resume changed state"
                )
            before = snapshot(tmp_path)
            assert _submit(store) == Receipt(job, created=False), "Recreated job"
            assert snapshot(tmp_path) == before, "Replay changed history"
            if state is jobs.State.RUNNING:
                assert creation.reconstruct(store, owner) == creation.Work(
                    _request(), _KEY, owner
                ), "Lost create key"
                advance(store, job.job, jobs.State.SUCCEEDED)
        with pytest.raises(jobs.TransitionError):
            creation.reconstruct(store, owner)


@pytest.mark.parametrize(
    "fault",
    [
        "UPDATE creation_requests SET name=x'616263'",
        "UPDATE creation_requests SET body=x'7b7d'",
        "UPDATE creation_requests SET key=randomblob(32)",
        "UPDATE creation_requests SET plan=randomblob(32)",
        "UPDATE creation_requests SET environment=randomblob(32)",
        "UPDATE creation_requests SET job=randomblob(32)",
        "DELETE FROM controls",
        "DELETE FROM execution_modes",
        "UPDATE execution_modes SET mode=2",
        "DELETE FROM idempotency",
        "UPDATE idempotency SET scope=randomblob(32)",
        (
            "INSERT INTO idempotency "
            "SELECT environment,scope,randomblob(32),job FROM idempotency"
        ),
        (
            "INSERT INTO idempotency "
            "SELECT environment,randomblob(32),randomblob(32),job FROM idempotency"
        ),
        (
            "INSERT INTO idempotency "
            "SELECT randomblob(32),scope,randomblob(32),job FROM idempotency"
        ),
    ],
)
def test_corrupt_request(tmp_path: Path, fault: str) -> None:
    """Any changed link prevents reconstruction through an earlier claim."""
    with ledger(tmp_path) as store:
        owner = _claim(store, "running")
        job = owner.attempt.job
        with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
            db.execute("PRAGMA foreign_keys=OFF")
            assert db.execute(fault).rowcount == 1, "Fault injection missed row"
        with pytest.raises(m.LedgerReferenceError):
            creation.reconstruct(store, owner)
        assert not recover(store, job).attempts, "Reserved damaged work"


def _deny(
    store: CreationStore, path: Path, work: creation.Work, failure: type[Exception]
) -> None:
    """Verify that the mutation boundary rejects work before invoking a child."""
    child = mock.AsyncMock(return_value=0)
    locks = EnvironmentLocks(path)
    with pytest.raises(failure):
        asyncio.run(creation.CreationWorker(store, locks).execute(work, child))
    child.assert_not_called()


def test_interleaved_cancel(tmp_path: Path) -> None:
    """Cancel after the mutation lock checks and before reserving intent."""
    with ledger(tmp_path) as store:
        owner = _claim(store, "running")
        work = creation.reconstruct(store, owner)
        original = creation._begin

        def cancel_then_begin(
            writer: CreationStore, authorized: creation.Work, job: m.Job
        ) -> None:
            """Commit cancellation through a completely independent connection."""
            with ledger(tmp_path) as rival, rival.transaction():
                rival.request_cancel(job.job)
            original(writer, authorized, job)

        with mock.patch.object(
            creation, "_begin", side_effect=cancel_then_begin
        ) as interleave:
            _deny(store, tmp_path, work, jobs.TransitionError)
        interleave.assert_called_once()
        assert store.cancelling(owner.attempt.job), "Cancellation missed the claim"
        assert not recover(store, owner.attempt.job).attempts, "Reserved after cancel"


@pytest.mark.parametrize("collision", ["killed", "missing-step", "ready"])
def test_distinct_keys(tmp_path: Path, collision: str) -> None:
    """A distinct key cannot authorize a second effect on a retained target."""
    if collision != "ready":
        assert asyncio.run(_launch(tmp_path, "after-intent")) == _LOST, "No loss"
        if collision == "missing-step":
            with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
                db.execute("PRAGMA foreign_keys=OFF")
                assert db.execute("DELETE FROM steps").rowcount == 1, "Intent missing"
        denial = jobs.TransitionError
    else:
        with ledger(tmp_path) as first:
            prior = _submit(first).job
        with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            resource = m.Digest.of(b"occupied").value
            db.execute(
                "INSERT INTO inventories VALUES (?,?)",
                (resource, prior.environment.value),
            )
            db.execute(
                "INSERT INTO readiness VALUES (?,?,?,?)",
                (prior.environment.value, prior.job.value, resource, b"occupied"),
            )
        denial = m.LedgerReferenceError
    with ledger(tmp_path) as store:
        owner = _claim(store, "running", m.Digest.of(b"second"))
        work = creation.reconstruct(store, owner)
        _deny(store, tmp_path, work, denial)
        assert not recover(store, owner.attempt.job).attempts, "Duplicate intent"


@pytest.mark.parametrize("foreign", ["scope", "environment", "key"])
def test_alias_after_resumes(tmp_path: Path, foreign: str) -> None:
    """Multiple valid resume rows cannot hide a disallowed reverse alias."""
    with ledger(tmp_path) as store:
        owner = _claim(store, "running")
        job = _submit(store).job
        for key in (b"one", b"two", b"three"):
            lifecycle.resume(store, job, key=m.Digest.of(key))
        assert creation.reconstruct(store, owner).key == _KEY, "Lost original"
        request = creation.request(_request(), _KEY)
        scope = {
            "scope": ("run", "create"),
            "environment": ("jobs", "resume"),
            "key": request.operation,
        }[foreign]
        alias = dc.replace(request, operation=scope)
        env = m.Digest.of(b"wrong") if foreign == "environment" else job.environment
        with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute(
                "INSERT INTO idempotency VALUES (?,?,?,?)",
                (
                    env.value,
                    alias.scope.value,
                    m.Digest.of(b"alien").value,
                    job.job.value,
                ),
            )
        with pytest.raises(m.LedgerReferenceError):
            creation.reconstruct(store, owner)


@pytest.mark.parametrize(
    "fault",
    [
        "UPDATE creation_requests SET name=zeroblob(50)",
        "UPDATE creation_requests SET body=zeroblob(16385)",
    ],
)
def test_projection_limit(tmp_path: Path, fault: str) -> None:
    """Oversized fields must never reach the adapter decoder."""
    with ledger(tmp_path) as store:
        owner = _claim(store, "running")
        with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
            db.execute("PRAGMA ignore_check_constraints=ON")
            changed = db.execute(fault)
            assert changed.rowcount == 1, "Oversize fixture missing"
        with (
            mock.patch("khufu.adapters.creation_records.restore_creation") as restore,
            pytest.raises(m.LedgerReferenceError),
        ):
            creation.reconstruct(store, owner)
        restore.assert_not_called()


def test_missing_control(tmp_path: Path) -> None:
    """A lost control record must never look like an uncancelled claim."""
    with ledger(tmp_path) as store:
        owner = _claim(store, "running")
        work = creation.reconstruct(store, owner)
        with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
            assert db.execute("DELETE FROM controls").rowcount == 1, "No control"
        before = snapshot(tmp_path)
        with store.transaction():
            store.request_cancel(owner.attempt.job)
        replay = creation.submit(store, work, _MANAGER, _MANAGER)
        assert replay is Refusal.LEDGER_BROKEN_REFERENCE, "Replayed missing control"
        _deny(store, tmp_path, work, m.LedgerReferenceError)
        assert snapshot(tmp_path) == before, "Backfilled control or created step"


def test_retained_receipt(tmp_path: Path) -> None:
    """Explicit retention still permits replay without resurrecting work."""
    with ledger(tmp_path) as store:
        job = _submit(store).job
        advance(store, job.job, jobs.State.CANCELLED)
        assert lifecycle.prune(store, job.job), "Prune did not commit"
        assert store.control(job.job) == "pruned", "Missing tombstone"
        assert _submit(store) == Receipt(job, created=False), "Recreated pruned job"
        assert not store.job_ids(), "Pruned job became visible"


def test_scope_swap(tmp_path: Path) -> None:
    """An identical fingerprint and caller key cannot authorize the other name."""
    with ledger(tmp_path) as store:
        owner = _claim(store, "running")
        other = dc.replace(_request(), environment_id="sibling")
        manager = Manager(creation.request(other, _KEY).plan.environment, 1000)
        sibling = creation.submit(
            store, creation.Candidate(other, _KEY), manager, manager
        )
        assert isinstance(sibling, Receipt), "Sibling admission failed"
        assert sibling.job.plan == _submit(store).job.plan, "Different fingerprint"
        work = creation.reconstruct(store, owner)
        _deny(store, tmp_path, dc.replace(work, creation=other), jobs.TransitionError)
        assert not recover(store, owner.attempt.job).attempts, "Intent crossed scope"


def test_failed_readback(tmp_path: Path) -> None:
    """A failed final verification undoes job, mode, mapping and request."""
    with ledger(tmp_path) as store:
        before = snapshot(tmp_path)
        with mock.patch.object(
            store, "creation_request", side_effect=m.LedgerReferenceError
        ) as verify:
            result = creation.submit(
                store, creation.Candidate(_request(), _KEY), _MANAGER, _MANAGER
            )
        verify.assert_called_once()
        assert result is Refusal.LEDGER_BROKEN_REFERENCE, "Lost readback refusal"
        assert snapshot(tmp_path) == before, "Partial admission survived rollback"
