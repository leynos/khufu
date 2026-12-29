"""Recovery across an unrecorded intent and an overlapping loss observation."""

import typing as typ
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger
from khufu.application.jobs import recover
from khufu.application.submission import submit
from khufu.application.supervision import claim, supervise
from khufu.domain import supervision as svc
from khufu.domain.jobs import State
from khufu.domain.submission import Receipt
from khufu.domain.supervision import (
    Attempt,
    Observation,
    Verdict,
    Worker,
)
from tests.submission_fixture import MANAGER, REQUEST, seed, snapshot

if typ.TYPE_CHECKING:
    from pathlib import Path

_ACTIVE = Observation(
    svc.Load.PRESENT, svc.Activity.RUNNING, svc.Outcome.SUCCESS, "b" * 32
)
_ABSENT = Observation(svc.Load.ABSENT, svc.Activity.IDLE, svc.Outcome.SUCCESS, "")


def _observer(inspect: mock.Mock) -> mock.Mock:
    """Supply a manager with one controlled inspection boundary.

    Returns
    -------
    mock.Mock
        A manager whose start and inspection calls remain observable.
    """
    return mock.Mock(probe=mock.Mock(return_value=MANAGER), inspect=inspect)


@pytest.fixture
def committed(tmp_path: Path) -> Attempt:
    """Stop after the durable submission and before worker reservation.

    Returns
    -------
    Attempt
        The deterministic first attempt for the newly committed job.
    """
    with ledger(tmp_path) as store:
        seed(store)
        reply = submit(store, REQUEST, MANAGER, MANAGER)
        assert isinstance(reply, Receipt), "Missing submission"
        assert reply.created, "Expected a new reservation"
        return Attempt(reply.job.job)


@pytest.mark.parametrize(
    ("seen", "expected"),
    [(_ABSENT, Verdict.UNKNOWN), (_ACTIVE, Verdict.ORPHAN), (None, Verdict.UNKNOWN)],
)
def test_replay_before_dispatch(
    tmp_path: Path, committed: Attempt, seen: Observation | None, expected: Verdict
) -> None:
    """Inspect the deterministic unit without adopting it or retrying launch."""
    host = _observer(mock.Mock(return_value=seen))
    before = snapshot(tmp_path)
    with ledger(tmp_path) as store:
        result = supervise(store, host, REQUEST, MANAGER)
    host.inspect.assert_called_once_with(committed)
    host.start.assert_not_called()
    assert result is expected, "Wrong classification for a missing worker record"
    assert snapshot(tmp_path) == before, "Replay changed durable state"


def test_loss_during_active_read(tmp_path: Path, committed: Attempt) -> None:
    """A later loss supersedes an active read even if the worker row is stable."""
    worker = Worker(committed, _ACTIVE.invocation)
    host = _observer(mock.Mock(return_value=_ABSENT))

    def stale_read(attempt: Attempt) -> Observation:
        """Return the old observation after another observer commits the loss.

        Returns
        -------
        Observation
            The prior live service report.
        """
        assert attempt == committed, "Inspected a different unit"
        with ledger(tmp_path) as other:
            supervise(other, host, REQUEST, MANAGER)
            assert other.worker(attempt.job) == worker, "Worker changed"
            assert recover(other, attempt.job).state is State.INTERRUPTED, (
                "Loss missing"
            )
        return _ACTIVE

    with ledger(tmp_path) as store:
        with store.transaction():
            store.save_worker(worker)
        assert claim(store, committed, _ACTIVE.invocation, _ACTIVE), "Claim refused"
        observer = _observer(mock.Mock(side_effect=stale_read))
        result = supervise(store, observer, REQUEST, MANAGER)
        assert result is Verdict.UNKNOWN, "Stale live observation trusted"
        assert store.history(committed.job) == (State.RUNNING, State.INTERRUPTED), (
            "Loss history changed"
        )


@pytest.mark.parametrize("reserved", [False, True], ids=["missing", "intent"])
def test_receipt_during_inspection(
    tmp_path: Path, committed: Attempt, *, reserved: bool
) -> None:
    """A concurrent dispatch can own a unit that first appeared unclaimed."""
    worker = Worker(committed, _ACTIVE.invocation)

    def dispatch(attempt: Attempt) -> Observation:
        """Commit a competing receipt and claim during inspection.

        Returns
        -------
        Observation
            The now-owned service, observed outside the replay transaction.
        """
        with ledger(tmp_path) as other:
            with other.transaction():
                other.save_worker(worker)
            assert claim(other, attempt, _ACTIVE.invocation, _ACTIVE), "Claim refused"
        return _ACTIVE

    host = _observer(mock.Mock(side_effect=dispatch))
    with ledger(tmp_path) as store:
        if reserved:
            with store.transaction():
                store.save_worker(Worker(committed))
        result = supervise(store, host, REQUEST, MANAGER)
        assert result is Verdict.UNKNOWN, "Stale ownership reported an orphan"
        assert store.worker(committed.job) == worker, "Replaced concurrent receipt"
        assert store.history(committed.job) == (State.RUNNING,), "Claim changed"
    host.inspect.assert_called_once_with(committed)
    host.start.assert_not_called()


@pytest.mark.parametrize(
    "reply", [svc.Start.INVALID, svc.Start.UNCERTAIN, svc.Accepted("0" * 32)]
)
def test_unverified_launch(tmp_path: Path, reply: svc.Start | svc.Accepted) -> None:
    """Local refusal and uncertain replies cannot mint a denial or a new attempt."""
    host = _observer(mock.Mock(return_value=_ABSENT))
    host.start.return_value = reply
    with ledger(tmp_path) as store:
        seed(store)
        initial = supervise(store, host, REQUEST, MANAGER)
        assert initial is Verdict.UNKNOWN, "Inferred denial or success"
        attempt = host.start.call_args.args[0]
        assert store.worker(attempt.job) == Worker(attempt), "Unverified receipt"
        before = snapshot(tmp_path)
        assert supervise(store, host, REQUEST, MANAGER) is Verdict.UNKNOWN, "Replay"
        host.start.assert_called_once_with(attempt)
        assert snapshot(tmp_path) == before, "Replay modified the intent"
