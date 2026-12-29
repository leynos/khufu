"""Refuse incomplete, corrupt or obsolete job-control evidence before effects."""

import contextlib
import dataclasses as dc
import sqlite3
import typing as typ
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application.job_controls import mutation
from khufu.application.supervision import claim
from khufu.domain.jobs import TransitionError
from khufu.domain.ledger import Digest, Job, LedgerError
from khufu.domain.supervision import Attempt, Stop, Worker
from tests.job_fixture import JOB, STEP, enqueue, enqueue_supervised
from tests.rejected_effect import assert_rejected
from tests.service_fixture import active_service

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def owner(tmp_path: Path) -> Worker:
    """Bind the owner to a verified invocation in a real ledger.

    Returns
    -------
    Worker
        Identity of the running worker.
    """
    attempt = Attempt(JOB)
    invocation = "e" * 32
    with ledger(tmp_path) as store:
        enqueue_supervised(store)
        with store.transaction():
            store.save_worker(Worker(attempt, invocation))
        seen = active_service(invocation)
        assert claim(store, attempt, invocation, seen), "Missing initial claim"
    return Worker(attempt, invocation)


def test_control_transaction(tmp_path: Path) -> None:
    """Neither cancellation nor retention can partially apply without a writer."""
    with ledger(tmp_path) as store:
        enqueue(store)
        for action in (store.request_cancel, store.discard):
            with pytest.raises(LedgerError, match="control transaction required"):
                action(JOB)
            assert store.control(JOB) is None, "Marker persisted outside transaction"
            assert store.steps(JOB)[0].step == STEP, "Lost step before commit"


def test_corrupt_marker(tmp_path: Path) -> None:
    """A damaged cancellation marker cannot authorize work or imply pruning."""
    with ledger(tmp_path) as store:
        enqueue(store)
        with store.transaction():
            store.request_cancel(JOB)
        assert store.cancelling(JOB), "Failed to write initial marker"
    with contextlib.closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
        db.execute("PRAGMA ignore_check_constraints = ON")
        changed = db.execute("UPDATE controls SET pruned=2")
        assert changed.rowcount == 1, "Fault injection missed the job"
    with (
        ledger(tmp_path) as reader,
        pytest.raises(LedgerError, match="invalid control marker"),
    ):
        reader.cancelling(JOB)


def test_cancel_before_lock(tmp_path: Path, owner: Worker) -> None:
    """A live invocation cannot enter the effect window after cancellation."""
    locks = EnvironmentLocks(tmp_path)
    with ledger(tmp_path) as store:
        with store.transaction():
            store.request_cancel(JOB)
        with pytest.raises(TransitionError):
            assert_rejected(
                mutation(store, locks, owner, timeout=0), "Cancelled owner admitted"
            )
    assert not list(tmp_path.glob("mutation-*.lock")), "Lock opened after cancellation"


def test_terminal_owner(tmp_path: Path, owner: Worker) -> None:
    """Reject a locally stopped worker before consulting the running row."""
    stopped = dc.replace(owner, stop=Stop("success", "0"))
    with ledger(tmp_path) as store, mock.patch.object(store, "worker") as read:
        with pytest.raises(TransitionError):
            assert_rejected(
                mutation(store, EnvironmentLocks(tmp_path), stopped, timeout=0),
                "Stopped worker admitted",
            )
        read.assert_not_called()


def test_job_replaced_while_waiting(tmp_path: Path, owner: Worker) -> None:
    """A changed plan fails the second identity check even for the same worker."""
    locks = EnvironmentLocks(tmp_path)
    with ledger(tmp_path) as store:
        initial = store.lookup(Job, JOB)
        assert initial is not None, "Missing job before replacement"
        replacement = dc.replace(initial, plan=Digest(b"replacement"))
        with (
            mock.patch.object(
                store, "lookup", side_effect=[initial, replacement]
            ) as read,
            pytest.raises(TransitionError),
        ):
            assert_rejected(
                mutation(store, locks, owner, timeout=1), "Changed job admitted"
            )
        assert read.call_args_list == [mock.call(Job, JOB)] * 2, "Wrong job checked"
        with locks.hold(initial.environment, 0):
            assert store.lookup(Job, JOB) == initial, "Mutation persisted a replacement"


def test_lock_link(tmp_path: Path) -> None:
    """Never follow a substituted lock name or write its target."""
    locks = EnvironmentLocks(tmp_path)
    environment = Digest(b"lock")
    with locks.hold(environment, 0):
        (lock,) = tmp_path.glob("mutation-*.lock")
    lock.unlink()
    target = tmp_path / "unrelated"
    target.write_bytes(b"untouched")
    lock.symlink_to(target)
    with pytest.raises(LedgerError, match="environment lock unavailable"):
        assert_rejected(locks.hold(environment, 0), "Accepted substituted lock")
    assert target.read_bytes() == b"untouched", "Changed unrelated target"


def test_cancel_after_receipt_before_reservation(tmp_path: Path) -> None:
    """A fresh receipt cannot dispatch after a concurrent queued cancellation."""
    from khufu.application import supervision
    from khufu.application.jobs import recover
    from khufu.application.lifecycle import cancel
    from khufu.application.submission import submit
    from khufu.domain.jobs import State
    from khufu.domain.submission import Refusal
    from khufu.domain.supervision import Verdict
    from tests.submission_fixture import MANAGER, REQUEST, seed

    host = mock.Mock()
    host.probe.return_value = MANAGER
    with ledger(tmp_path) as store:
        seed(store)
        receipt = submit(store, REQUEST, MANAGER, MANAGER)
        assert not isinstance(receipt, Refusal), "Expected durable submission"
        assert receipt.created, "Replay would bypass reservation"
        job = receipt.job.job
        stop = mock.Mock()
        with ledger(tmp_path) as writer:
            assert cancel(writer, job, stop) is State.CANCELLED, "Not cancelled"
        stop.assert_not_called()
        # Resume the original caller at the return from its completed submit.
        with mock.patch.object(supervision, "submit", return_value=receipt):
            assert (
                supervision.supervise(store, host, REQUEST, MANAGER) is Verdict.UNKNOWN
            ), "Invented a service verdict"
        host.start.assert_not_called()
        host.inspect.assert_not_called()
        assert store.worker(job) is None, "Reserved a worker after cancellation"
        assert recover(store, job).state is State.CANCELLED, "Lost cancellation"


@pytest.mark.parametrize("identity", [None, "0" * 32, "A" * 32])
def test_unowned_completion(identity: str | None) -> None:
    """A malformed identity cannot release history or settle cancellation."""
    from khufu.application.job_controls import Observers
    from khufu.application.lifecycle import _retained
    from tests.service_fixture import ABSENT_SERVICE

    invalid = Worker(Attempt(JOB), identity, Stop("success", "0", "b" * 32))
    assert _retained(invalid), "Unverified stop released history"
    assert not Observers(lambda _: ABSENT_SERVICE).gone(invalid), "Trusted bad stop"
