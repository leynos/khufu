"""Reconcile service loss, effect observations and a lock-starved worker."""

import typing as typ
from unittest import mock

import pytest

from khufu import worker
from khufu.adapters.ledger import ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application.jobs import advance, recover
from khufu.application.lifecycle import Observers, cancel, resume
from khufu.application.supervision import claim
from khufu.domain.jobs import Result, State
from khufu.domain.ledger import Job
from khufu.domain.supervision import Attempt, Observation, Worker
from tests.job_fixture import FIRST, JOB, enqueue_supervised, observed

if typ.TYPE_CHECKING:
    from pathlib import Path

_ACTIVE = Observation("loaded", "active", "success", "c" * 32)
_ABSENT = Observation("not-found", "inactive", "success", "")


@pytest.fixture
def running(tmp_path: Path) -> Job:
    """Prepare a verified running job.

    Returns
    -------
    Job
        Durable identity for a worker with no finalizer.
    """
    with ledger(tmp_path) as store:
        enqueue_supervised(store)
        attempt = Attempt(JOB)
        with store.transaction():
            store.save_worker(Worker(attempt, _ACTIVE.invocation))
        assert claim(store, attempt, _ACTIVE.invocation, _ACTIVE), "Claim failed"
        job = store.lookup(Job, JOB)
        assert job, "Missing job"
        return job


@pytest.mark.parametrize(
    ("seen", "expected"),
    [(_ABSENT, State.CANCELLED), (None, State.QUEUED), (_ACTIVE, State.QUEUED)],
)
def test_unconfirmed_start(
    tmp_path: Path, seen: Observation | None, expected: State
) -> None:
    """Inspect an unconfirmed start without signalling a merely similar unit."""
    stop = mock.Mock()
    inspect = mock.Mock(return_value=seen)
    with ledger(tmp_path) as store:
        enqueue_supervised(store)
        intent = Worker(Attempt(JOB))
        with store.transaction():
            store.save_worker(intent)
        assert cancel(store, JOB, stop, inspect=inspect) is expected, "Wrong recovery"
        inspect.assert_called_once_with(intent.attempt)
        stop.assert_not_called()
        assert store.worker(JOB) == intent, "Invented a start or stop receipt"


def test_lost_worker(tmp_path: Path, running: Job) -> None:
    """A missing worker without open effects can settle without a finalizer."""
    with ledger(tmp_path) as store:
        result = cancel(store, running.job, lambda _: False, inspect=lambda _: _ABSENT)
        assert result is State.CANCELLED, "Lost service still running"


@pytest.mark.parametrize(
    ("result", "expected"),
    [(Result.FAILURE, State.FAILED), (Result.AMBIGUOUS, State.INDETERMINATE)],
)
def test_observed_resume(
    tmp_path: Path, running: Job, result: Result, expected: State
) -> None:
    """Persist matching observations exactly once and retire old cancellation."""
    with ledger(tmp_path) as store:
        advance(store, JOB, FIRST)
        state = cancel(store, JOB, lambda _: False, inspect=lambda _: _ABSENT)
        assert state is State.INTERRUPTED, "Lost external effect"
        assert store.cancelling(JOB), "Cancellation forgotten before recovery"
        observer = mock.Mock(return_value=observed(result))
        for _ in range(2):
            assert (
                resume(store, running, observers=Observers(lambda _: _ABSENT, observer))
                is expected
            ), "Recovery not durable"
        observer.assert_called_once_with(FIRST)
        assert not store.cancelling(JOB), "Leaked attempt cancellation"
        assert recover(store, JOB).attempts[0].outcome == observed(result), (
            "Lost evidence"
        )


def test_worker_contention(
    tmp_path: Path, running: Job, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The actual worker exits with conflict before any effect if locked."""
    monkeypatch.setenv("INVOCATION_ID", _ACTIVE.invocation)
    args = ["worker", "run", str(tmp_path), JOB.value.hex(), "1"]
    with (
        mock.patch.object(worker, "sys", argv=args),
        mock.patch.object(worker, "enter", return_value=True),
    ):
        with EnvironmentLocks(tmp_path).hold(running.environment, 0):
            blocked = worker.main(timeout=0)
        released = worker.main(timeout=0)
        assert (blocked, released) == (5, 7), "Lock bypass or invented operation"
    with ledger(tmp_path) as store:
        assert store.history(JOB) == (State.RUNNING,), "Worker fabricated an outcome"


def test_unavailable_effect_observer(tmp_path: Path, running: Job) -> None:
    """An unavailable operation cannot certify absence or trigger a retry."""
    with ledger(tmp_path) as store:
        advance(store, JOB, FIRST)
        advance(store, JOB, State.INTERRUPTED)
        state = resume(store, running, observers=Observers(lambda _: _ABSENT))
        assert state is State.INDETERMINATE, "Guessed an external result"
        (attempt,) = recover(store, JOB).attempts
        assert attempt.outcome is None, "Fabricated an outcome"


def test_replacement_during_recovery(tmp_path: Path, running: Job) -> None:
    """A competing worker invalidates an external read before it is stored."""
    from khufu.domain.jobs import Intent
    from khufu.domain.jobs import Observation as Evidence

    def replace(intent: Intent) -> Evidence:
        """Commit a replacement using a second connection during inspection.

        Returns
        -------
        Evidence
            The stale result which must never reach the ledger.
        """
        assert intent == FIRST, "Observed a different attempt"
        with ledger(tmp_path) as other, other.transaction():
            other.save_worker(Worker(Attempt(JOB, 2), "b" * 32))
        return observed(Result.FAILURE)

    with ledger(tmp_path) as store:
        advance(store, JOB, FIRST)
        advance(store, JOB, State.INTERRUPTED)
        checks = Observers(lambda _: _ABSENT, replace)
        assert resume(store, running, observers=checks) is State.RECONCILING, (
            "Overwrote replacement"
        )
        assert recover(store, JOB).attempts[0].outcome is None, "Stored stale evidence"


def test_foreign_attempt_evidence(tmp_path: Path, running: Job) -> None:
    """An observer cannot attach a different attempt's evidence."""
    import dataclasses as dc

    from khufu.domain.jobs import TransitionError

    foreign = dc.replace(observed(Result.SUCCESS), attempt=JOB)
    checks = Observers(lambda _: _ABSENT, lambda _: foreign)
    with ledger(tmp_path) as store:
        advance(store, JOB, FIRST)
        advance(store, JOB, State.INTERRUPTED)
        with pytest.raises(TransitionError):
            resume(store, running, observers=checks)
        assert recover(store, JOB).attempts[0].outcome is None, "Foreign effect stored"


@pytest.mark.parametrize(("action", "expected"), [("run", 7), ("finalize", 0)])
def test_worker_without_mutation(action: str, expected: int) -> None:
    """Neither a rejected claim nor a finalizer may enter the effect window."""
    with (
        mock.patch.object(worker, "sys", argv=["worker", action]),
        mock.patch.object(worker, "enter", return_value=action == "finalize"),
    ):
        assert worker.main() == expected, "Unexpected dispatch"
