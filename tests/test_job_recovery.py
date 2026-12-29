"""Reconcile service loss, effect observations and a lock-starved worker."""

import dataclasses as dc
import typing as typ
from unittest import mock

import pytest

from khufu import worker
from khufu.adapters.ledger import ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application.jobs import advance, recover
from khufu.application.lifecycle import Observers, cancel, resume
from khufu.application.supervision import claim
from khufu.domain.jobs import Effect, Result, State
from khufu.domain.ledger import Job
from khufu.domain.supervision import Attempt, Observation, Worker
from tests.job_fixture import FIRST, JOB, enqueue_supervised, observed
from tests.service_fixture import ABSENT_SERVICE as _ABSENT
from tests.service_fixture import active_service

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.domain.jobs import Change
    from khufu.domain.ledger import Digest

_ACTIVE = active_service("c" * 32)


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


@pytest.mark.parametrize("seen", [_ABSENT, None, _ACTIVE])
def test_unconfirmed_start(tmp_path: Path, seen: Observation | None) -> None:
    """Inspect an unconfirmed start without signalling a merely similar unit."""
    stop = mock.Mock()
    inspect = mock.Mock(return_value=seen)
    with ledger(tmp_path) as store:
        enqueue_supervised(store)
        intent = Worker(Attempt(JOB))
        with store.transaction():
            store.save_worker(intent)
        result = cancel(store, JOB, stop, inspect=inspect)
        assert result is State.QUEUED, "Premature recovery"
        assert store.cancelling(JOB), "Cancellation not recorded"
        inspect.assert_called_once_with(intent.attempt)
        stop.assert_not_called()
        assert store.worker(JOB) == intent, "Invented a start or stop receipt"


def test_lost_worker(tmp_path: Path, running: Job) -> None:
    """A missing worker without open effects can settle without a finalizer."""
    with ledger(tmp_path) as store:
        result = cancel(store, running.job, lambda _: False, inspect=lambda _: _ABSENT)
        assert result is State.CANCELLED, "Lost service still running"


@pytest.mark.parametrize("result", [Result.FAILURE, Result.AMBIGUOUS, Result.SUCCESS])
@pytest.mark.parametrize("effect", [Effect.MIGRATE, Effect.DEPLOY])
def test_observed_resume(
    tmp_path: Path, running: Job, result: Result, effect: Effect
) -> None:
    """Persist matching observations exactly once and retire old cancellation."""
    expected = State.FAILED if result is Result.FAILURE else State.INDETERMINATE
    with ledger(tmp_path) as store:
        intent = dc.replace(FIRST, effect=effect)
        advance(store, JOB, intent)
        state = cancel(store, JOB, lambda _: False, inspect=lambda _: _ABSENT)
        assert state is State.INTERRUPTED, "Lost external effect"
        assert store.cancelling(JOB), "Cancellation forgotten before recovery"
        observer = mock.Mock(return_value=observed(result))
        sink = mock.Mock()
        checks = Observers(lambda _: _ABSENT, observer, sink=sink)
        for _ in range(2):
            actual = resume(store, running, observers=checks)
            assert actual is expected, "Wrong recovery"
        sink.emit.assert_not_called()
        observer.assert_called_once_with(intent)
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


def test_resume_during_cancel(tmp_path: Path, running: Job) -> None:
    """A late stop acknowledgement cannot overwrite completed reconciliation."""
    observer = mock.Mock(return_value=observed(Result.FAILURE))

    def competing_resume(owner: Worker) -> bool:
        """Recover the interrupted effect while the first caller awaits stop.

        Returns
        -------
        bool
            No further signal was sent.
        """
        assert owner.attempt.job == running.job, "Wrong stop target"
        with ledger(tmp_path) as other:
            assert other.cancelling(JOB), "Stop preceded cancellation commit"
            advance(other, JOB, State.INTERRUPTED)
            checks = Observers(lambda _: _ABSENT, observer)
            assert resume(other, running, observers=checks) is State.FAILED, "Lost race"
        return False

    with ledger(tmp_path) as store:
        advance(store, JOB, FIRST)
        result = cancel(store, JOB, competing_resume, inspect=lambda _: _ABSENT)
    observer.assert_called_once_with(FIRST)
    assert result is State.FAILED, "Late cancellation overwrote recovery"
    with ledger(tmp_path) as reopened:
        assert not reopened.cancelling(JOB), "Retired cancellation returned"
        run = recover(reopened, JOB)
        assert run.state is State.FAILED, "Final result lost"
        assert run.attempts[0].outcome == observed(Result.FAILURE), "Lost evidence"


@pytest.mark.parametrize("after", [False, True])
@pytest.mark.parametrize("boundary", ["request_cancel", "record"])
def test_cancel_record_failure(
    tmp_path: Path, running: Job, boundary: str, *, after: bool
) -> None:
    """Only a committed request can survive a failed cancellation transaction."""
    stop = mock.Mock(return_value=False)
    with ledger(tmp_path) as store:
        original = getattr(store, boundary)

        def disrupt(*args: object) -> None:
            """Interrupt either side of the real write.

            Raises
            ------
            InterruptedError
                At the selected record boundary.
            """
            if after:
                original(*args)
            raise InterruptedError

        with (
            mock.patch.object(store, boundary, disrupt),
            pytest.raises(InterruptedError),
        ):
            cancel(store, running.job, stop, inspect=lambda _: _ABSENT)
    committed = boundary == "record"
    assert stop.call_count == int(committed), "Stop crossed transaction boundary"
    with ledger(tmp_path) as reopened:
        assert reopened.cancelling(JOB) is committed, "Wrong cancellation marker"
        assert recover(reopened, JOB).state is State.RUNNING, "Leaked partial result"
        state = cancel(reopened, JOB, stop, inspect=lambda _: _ABSENT)
        assert state is State.CANCELLED, "Retry could not settle"


@pytest.mark.parametrize("after", [False, True])
@pytest.mark.parametrize("index", [1, 2, 3], ids=["barrier", "observation", "decision"])
def test_reconciliation_record_failure(
    tmp_path: Path, running: Job, index: int, *, after: bool
) -> None:
    """Rollback the affected transaction and recover without duplicate evidence."""
    checks = Observers(lambda _: _ABSENT, lambda _: observed(Result.FAILURE))
    with ledger(tmp_path) as store:
        advance(store, JOB, FIRST)
        cancel(store, JOB, lambda _: False, inspect=lambda _: _ABSENT)
        original = store.record
        calls = 0

        def disrupt(job: Digest, change: Change, event: Digest | None) -> None:
            """Interrupt the real transaction at one write.

            Raises
            ------
            InterruptedError
                Before or after the requested record.
            """
            nonlocal calls
            calls += 1
            if calls != index or after:
                original(job, change, event)
            if calls == index:
                raise InterruptedError

        with (
            mock.patch.object(store, "record", disrupt),
            pytest.raises(InterruptedError),
        ):
            resume(store, running, observers=checks)
    with ledger(tmp_path) as reopened:
        expected = State.INTERRUPTED if index == 1 else State.RECONCILING
        run = recover(reopened, JOB)
        assert run.state is expected, "Barrier and evidence committed together"
        assert reopened.cancelling(JOB) is (index == 1), "Marker out of sync"
        assert run.attempts[0].outcome is None, "Partial evidence survived"
        assert resume(reopened, running, observers=checks) is State.FAILED, (
            "Retry failed"
        )
        history = reopened.history(JOB)
        assert history.count(State.RECONCILING) == 1, "Duplicate barrier"
        assert history.count(observed(Result.FAILURE)) == 1, "Duplicate evidence"


@pytest.mark.parametrize("after", [False, True])
def test_stop_interruption(tmp_path: Path, running: Job, *, after: bool) -> None:
    """A missing stop reply must never certify the fate of an external effect."""
    signal = mock.Mock()

    def interrupt(owner: Worker) -> bool:
        """Lose the caller just before or after submitting the stop request.

        Raises
        ------
        InterruptedError
            No acknowledgement reached the caller.
        """
        if after:
            signal(owner)
        raise InterruptedError

    with ledger(tmp_path) as store:
        advance(store, running.job, FIRST)
        with pytest.raises(InterruptedError):
            cancel(store, JOB, interrupt)
    assert signal.call_count == int(after), "Missed stop boundary"
    with ledger(tmp_path) as other:
        assert other.cancelling(JOB), "Lost stop request"
        assert recover(other, JOB).state is State.RUNNING, "Assumed service loss"
        retry = mock.Mock(return_value=False)
        state = cancel(other, JOB, retry, inspect=lambda _: _ABSENT)
        retry.assert_called_once_with(other.worker(JOB))
        assert state is State.INTERRUPTED, "Unresolved effect marked cancelled"


@pytest.mark.parametrize(
    ("latest", "expected"),
    [(Result.SUCCESS, State.INDETERMINATE), (Result.FAILURE, State.FAILED)],
)
def test_retry_outcome(
    tmp_path: Path, running: Job, latest: Result, expected: State
) -> None:
    """Only the current attempt determines failure after a permitted retry."""
    import dataclasses as dc

    from khufu.domain.jobs import RetryRequest
    from khufu.domain.ledger import Digest

    retry = dc.replace(FIRST, attempt=Digest.of(b"replacement"))
    evidence = dc.replace(observed(latest), attempt=retry.attempt)
    with ledger(tmp_path) as store:
        for change in (
            FIRST,
            observed(Result.FAILURE),
            RetryRequest(FIRST.step, FIRST.attempt),
            retry,
        ):
            advance(store, JOB, change)
        cancel(store, JOB, lambda _: False, inspect=lambda _: _ABSENT)
        observer = mock.Mock(return_value=evidence)
        state = resume(store, running, observers=Observers(lambda _: _ABSENT, observer))
        observer.assert_called_once_with(retry)
        assert state is expected, "Classified superseded failure"
    with ledger(tmp_path) as reopened:
        run = recover(reopened, JOB)
        assert run.state is expected, "Decision lost"
        assert [a.outcome for a in run.attempts] == [
            observed(Result.FAILURE),
            evidence,
        ], "Lost attempts"


def test_success_cannot_retry(tmp_path: Path, running: Job) -> None:
    """An earlier successful attempt forbids a replacement on that step."""
    from khufu.domain.jobs import RetryRequest, TransitionError

    with ledger(tmp_path) as store:
        advance(store, running.job, FIRST)
        advance(store, JOB, observed(Result.SUCCESS))
        before = store.history(JOB)
        with pytest.raises(TransitionError):
            advance(store, JOB, RetryRequest(FIRST.step, FIRST.attempt))
        assert store.history(JOB) == before, "Retried successful effect"


def test_injected_observer_deadline(tmp_path: Path, running: Job) -> None:
    """Poll until the exact deadline without sleeping or settling a live job."""
    from khufu.application.job_controls import observe

    clock = mock.Mock()
    clock.monotonic.configure_mock(side_effect=[2, 2, 2.125, 2.1875])
    with ledger(tmp_path) as store:
        before = store.history(JOB)
        result = observe(store, running.job, wait=0.1875, clock=clock)
        assert result is None, "Missing timeout"
        assert store.history(JOB) == before, "Observer wrote history"
    assert clock.sleep.call_args_list == [mock.call(0.1), mock.call(0.0625)], (
        "Wrong poll interval"
    )
