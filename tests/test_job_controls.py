"""Reopen durable state across observation, ownership loss and release.

Exercise the application service against independent SQLite connections and
the real mutation lock without requiring a systemd user session.
"""

import contextlib
import dataclasses as dc
import typing as typ

import pytest

from khufu.adapters.ledger import ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application.job_controls import mutation, observe
from khufu.application.jobs import advance
from khufu.application.submission import submit
from khufu.application.supervision import claim, finalize
from khufu.domain.jobs import State, TransitionError
from khufu.domain.ledger import LedgerError
from khufu.domain.submission import Receipt
from khufu.domain.supervision import Attempt, Observation, Stop, Worker
from khufu.ports.mutation_lock import LockBusyError
from tests.rejected_effect import assert_rejected
from tests.submission_fixture import ENV, MANAGER, REQUEST, pending_job, seed, snapshot

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from khufu.domain.ledger import Digest

_UID = "a" * 32


@pytest.fixture
def queued(tmp_path: Path) -> Attempt:
    """Prepare a submitted identity without claiming the worker.

    Returns
    -------
    Attempt
        First attempt for a newly submitted job.
    """
    return Attempt(pending_job(tmp_path).job)


@pytest.fixture
def running(tmp_path: Path, queued: Attempt) -> Worker:
    """Commit a claimed job before starting another reader.

    Returns
    -------
    Worker
        Identity of the only verified attempt.
    """
    with ledger(tmp_path) as store:
        attempt = queued
        seen = Observation("loaded", "active", "success", _UID)
        with store.transaction():
            store.save_worker(Worker(attempt, _UID))
        assert claim(store, attempt, _UID, seen), "claim failed"
    return Worker(attempt, _UID)


def test_wait_is_independent(tmp_path: Path, running: Worker) -> None:
    """The observer can expire inside a live mutation and return later."""
    locks = EnvironmentLocks(tmp_path)
    job = running.attempt.job
    with ledger(tmp_path) as writer, ledger(tmp_path) as reader:
        before = snapshot(tmp_path)
        with mutation(writer, locks, running, timeout=1) as owned:
            assert owned.environment == ENV, "wrong owner"
            assert observe(reader, job) is State.RUNNING, "worker not active"
            assert observe(reader, job, wait=0.01) is None, "wait did not expire"
            assert snapshot(tmp_path) == before, "observer wrote history"
            with pytest.raises(LockBusyError):
                assert_rejected(
                    locks.hold(ENV, 0), "worker did not hold the mutation lock"
                )
            advance(writer, job, State.FAILED)
        assert observe(reader, job, wait=0) is State.FAILED, "lost terminal state"
        assert observe(reader, job) is State.FAILED, "plain read lost state"
        with pytest.raises(ValueError, match="invalid observer timeout"):
            observe(reader, job, wait=float("nan"))


def test_stale_worker(tmp_path: Path, running: Worker) -> None:
    """Wrong invocation and stale state fail before entering an effect."""
    locks = EnvironmentLocks(tmp_path)
    with ledger(tmp_path) as store:
        wrong = dc.replace(running, invocation="b" * 32)
        with pytest.raises(TransitionError):
            assert_rejected(
                mutation(store, locks, wrong, timeout=0), "wrong invocation"
            )
        advance(store, running.attempt.job, State.INTERRUPTED)
        with pytest.raises(TransitionError):
            assert_rejected(mutation(store, locks, running, timeout=0), "stale worker")


def test_finalizer_race(tmp_path: Path, running: Worker) -> None:
    """A finalizer can commit during acquisition and revoke the waiting owner."""

    class FinishDuringWait:
        """Force the race while a second writer can still commit."""

        @contextlib.contextmanager
        def hold(self, environment: Digest, timeout: float) -> cabc.Generator[None]:
            """Insert the competing finalizer at a controlled boundary.

            Yields
            ------
            None
                The worker must now recheck its invocation.
            """
            assert environment == ENV, "wrong lock"
            assert timeout == 1, "wrong deadline"
            with ledger(tmp_path) as other:
                assert finalize(
                    other, running.attempt, _UID, Stop("signal", "TERM", "d" * 32)
                ), "finalization failed"
            yield

    with ledger(tmp_path) as store, pytest.raises(TransitionError):
        assert_rejected(
            mutation(store, FinishDuringWait(), running, timeout=1),
            "effect after worker loss",
        )


def test_prune_preserves_replay(tmp_path: Path, running: Worker) -> None:
    """Pruning cannot remove live history or reopen the idempotency key."""
    from khufu.application.lifecycle import prune

    sentinel = tmp_path / "cluster"
    sentinel.write_bytes(b"untouched")
    job = running.attempt.job
    with ledger(tmp_path) as store:
        assert not prune(store, job), "live job removed"
        assert sentinel.read_bytes() == b"untouched", "Prune altered cluster"
        advance(store, job, State.SUCCEEDED)
        assert not prune(store, job), "unconfirmed worker removed"
        assert sentinel.read_bytes() == b"untouched", "Prune altered cluster"
        assert finalize(store, running.attempt, _UID, Stop("success", "0", "f" * 32)), (
            "finalization failed"
        )
        assert prune(store, job), "terminal job not pruned"
        assert sentinel.read_bytes() == b"untouched", "Prune altered cluster"
    with ledger(tmp_path) as reopened:
        assert not prune(reopened, job), "tombstone removed twice"
        assert not reopened.job_ids(), "pruned job listed"
        replay = submit(reopened, REQUEST, MANAGER, MANAGER)
        assert isinstance(replay, Receipt), "lost key"
        assert not replay.created, "prune enabled redispatch"
        assert replay.job.job == job, "wrong replay identity"
        with pytest.raises(LedgerError, match="unavailable job history"):
            observe(reopened, job)


def test_durable_cancel(tmp_path: Path, running: Worker) -> None:
    """The stop boundary observes a committed request before signalling."""
    from khufu.application.lifecycle import cancel

    def stop(owner: Worker) -> bool:
        """Check intent through an independent connection.

        Returns
        -------
        bool
            Whether the stop event was recorded.
        """
        with ledger(tmp_path) as observer:
            assert owner == running, "wrong invocation"
            assert observer.cancelling(owner.attempt.job), "request not durable"
            return finalize(
                observer, owner.attempt, _UID, Stop("signal", "TERM", "d" * 32)
            )

    with ledger(tmp_path) as store:
        job = running.attempt.job
        assert store.job_ids() == (job,), "job unavailable"
        assert cancel(store, job, stop) is State.CANCELLED, "cancel failed"
        assert observe(store, job) is State.CANCELLED, "result not durable"


def test_resume_requires_evidence(tmp_path: Path, running: Worker) -> None:
    """An interrupted task cannot be resumed over a possibly live worker."""
    from khufu.application.lifecycle import resume
    from khufu.domain.ledger import Job

    job = running.attempt.job
    with ledger(tmp_path) as store:
        expected = store.lookup(Job, job)
        assert expected, "missing row"
        with pytest.raises(ValueError, match="stale job identity"):
            resume(store, dc.replace(expected, plan=ENV))
        advance(store, job, State.INTERRUPTED)
        assert resume(store, expected) is State.INTERRUPTED, "overlapping worker"
        assert finalize(
            store, running.attempt, _UID, Stop("signal", "TERM", "d" * 32)
        ), "finalization failed"
        assert resume(store, expected) is State.FAILED, "missing failed service"
        assert resume(store, expected) is State.FAILED, "unexpected replay"


@pytest.mark.parametrize("dispatched", [False, True])
def test_cancel_before_claim(
    tmp_path: Path, queued: Attempt, *, dispatched: bool
) -> None:
    """Cancel either before dispatch or while the manager reply is missing."""
    from unittest import mock

    from khufu.application.lifecycle import cancel

    with ledger(tmp_path) as store:
        job = queued.job
        attempt = queued
        if dispatched:
            with store.transaction():
                store.save_worker(Worker(attempt))
        stop = mock.Mock(return_value=False)
        result = cancel(store, job, stop)
        stop.assert_not_called()
        if dispatched:
            assert result is State.QUEUED, "unconfirmed start ignored"
            with store.transaction():
                store.save_worker(Worker(attempt, _UID))
            seen = Observation("loaded", "active", "success", _UID)
            assert not claim(store, attempt, _UID, seen), "late effects allowed"
        assert observe(store, job) is State.CANCELLED, "late claim escaped cancel"


def test_unresolved_effect(tmp_path: Path, running: Worker) -> None:
    """A trusted service stop is no proof about an accepted external effect."""
    from khufu.application.ledger import append
    from khufu.application.lifecycle import cancel, prune
    from khufu.domain.ledger import Step
    from tests.job_fixture import FIRST

    sentinel = tmp_path / "cluster"
    sentinel.write_bytes(b"untouched")
    job = running.attempt.job
    with ledger(tmp_path) as store:
        append(store, Step(FIRST.step, job))
        advance(store, job, FIRST)
        result = cancel(
            store,
            job,
            lambda owner: finalize(
                store, owner.attempt, _UID, Stop("signal", "TERM", "d" * 32)
            ),
        )
        assert result is State.INTERRUPTED, "lost intent"
        assert store.cancelling(job), "Missed cancellation race"
        assert not prune(store, job), "removed uncertainty"
        assert sentinel.read_bytes() == b"untouched", "Prune altered cluster"
        assert store.events(job), "missing intent event"


def test_page_boundary(tmp_path: Path) -> None:
    """Enumerate an exact page and one additional row in stable digest order."""
    from khufu.application.ledger import append
    from khufu.domain.ledger import Digest, Job

    keys = tuple(Digest(str(i).encode()) for i in range(101))
    with ledger(tmp_path) as store:
        seed(store)
        append(store, *(Job(key, REQUEST.plan.plan, ENV) for key in keys))
        first = store.job_ids(environment=ENV)
        assert len(first) == 100, "unbounded first page"
        last = store.job_ids(after=first[-1])
        assert first + last == tuple(sorted(keys, key=lambda x: x.value)), "lost key"
        assert not store.job_ids(environment=keys[0]), "cross-environment read"


def test_unclaimed_running_job(tmp_path: Path, queued: Attempt) -> None:
    """A running state alone cannot identify any service to stop."""
    from unittest import mock

    from khufu.application.lifecycle import cancel

    stop = mock.Mock()
    with ledger(tmp_path) as store:
        advance(store, queued.job, State.RUNNING)
        assert cancel(store, queued.job, stop) is State.RUNNING, "Guessed an owner"
        assert store.cancelling(queued.job), "Lost cancellation request"
        assert store.worker(queued.job) is None, "Invented a worker"
        stop.assert_not_called()


def test_expired_stop(tmp_path: Path, running: Worker) -> None:
    """A leader exit alone cannot stand in for the finalizer."""
    from unittest import mock

    from khufu.application import lifecycle

    job = running.attempt.job
    clock = mock.Mock()
    clock.monotonic.configure_mock(side_effect=[0, 1, 5])
    with ledger(tmp_path) as store:
        result = lifecycle.cancel(store, job, lambda _: True, clock=clock)
        assert result is State.RUNNING, "Lost pending worker"
        assert store.cancelling(job), "Lost stop request"
        assert store.worker(job) == running, "Invented a finalizer"
        assert clock.sleep.call_args_list == [mock.call(0.05)], "Unbounded polling"


def test_replacement_during_stop(tmp_path: Path, running: Worker) -> None:
    """The old stop cannot settle a new attempt that now owns the job."""
    from khufu.application.lifecycle import cancel

    job = running.attempt.job
    replacement = Worker(Attempt(job, 2), "f" * 32, Stop("signal", "TERM", "d" * 32))

    def replace(owner: Worker) -> bool:
        """Publish the newer service's result on a competing connection.

        Returns
        -------
        bool
            Whether this callback saw the old worker.
        """
        with ledger(tmp_path) as other, other.transaction():
            other.save_worker(replacement)
        return owner == running

    with ledger(tmp_path) as store:
        assert cancel(store, job, replace) is State.RUNNING, (
            "Settled a different attempt"
        )
        assert store.worker(job) == replacement, "Missing competing result"


def test_completion_during_stop(tmp_path: Path, running: Worker) -> None:
    """An independently completed application outranks a racing cancellation."""
    from unittest import mock

    from khufu.application.lifecycle import cancel

    job = running.attempt.job

    def complete(owner: Worker) -> bool:
        """Commit a terminal outcome while a stop request is in flight.

        Returns
        -------
        bool
            A stop was no longer necessary.
        """
        with ledger(tmp_path) as other:
            advance(other, owner.attempt.job, State.SUCCEEDED)
        return False

    with ledger(tmp_path) as store:
        assert cancel(store, job, complete) is State.SUCCEEDED, "Completion lost"
        retry = mock.Mock()
        assert cancel(store, job, retry) is State.SUCCEEDED, "Retry changed result"
        retry.assert_not_called()


def test_resume_lost_plan(tmp_path: Path, running: Worker) -> None:
    """A stale plan cannot authorize a recovery key reservation."""
    from unittest import mock

    from khufu.application.lifecycle import resume
    from khufu.domain.ledger import Job

    with ledger(tmp_path) as store:
        job = store.lookup(Job, running.attempt.job)
        assert job, "Missing job fixture"
        advance(store, job.job, State.INTERRUPTED)
        before = snapshot(tmp_path)
        with (
            mock.patch.object(store, "lookup", side_effect=[job, None]),
            pytest.raises(ValueError, match="stale plan identity"),
        ):
            resume(store, job, key=ENV)
        assert snapshot(tmp_path) == before, "Changed state despite missing plan"


def test_cancel_after_persisted_stop(tmp_path: Path, running: Worker) -> None:
    """Settle a legacy worker stop without signalling the completed process."""
    from unittest import mock

    from khufu.application.lifecycle import cancel

    with ledger(tmp_path) as store:
        job = running.attempt.job
        with store.transaction():
            store.save_worker(dc.replace(running, stop=Stop("signal", "TERM")))
        stop = mock.Mock()
        result = cancel(store, job, stop)
        assert result is State.CANCELLED, "Historical service remained running"
        assert not stop.called, "Sent a signal after finalization"
        assert observe(store, job) is State.CANCELLED, "Lost durable cancellation"
