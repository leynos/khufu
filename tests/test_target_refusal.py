"""Exercise durable target policy refusals at the supervised mutation window."""

import sqlite3
import typing as typ
from contextlib import closing
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger, read_ledger
from khufu.application import lifecycle, supervision, target
from khufu.application.jobs import advance, recover
from khufu.domain import bootstrap
from khufu.domain.bootstrap import TargetMismatchError
from khufu.domain.jobs import State, TransitionError
from khufu.domain.ledger import LedgerError, Step
from khufu.domain.supervision import Stop
from tests.job_fixture import FIRST
from tests.submission_fixture import snapshot
from tests.test_job_controls import queued as queued
from tests.test_job_controls import running as running
from tests.test_target_verification import _LIVE, _RECORDED
from tests.test_target_verification_hypothesis import _PATHS, _change
from tests.test_target_worker import _assert_refused
from tests.test_target_worker import worker as worker

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_replay_and_prune(tmp_path: Path, worker: target.TargetWorker) -> None:
    """Reopening and finalizing preserve a single terminal edge until pruning."""
    owner = worker.owner
    attempt = owner.attempt
    command = mock.Mock()
    with ledger(tmp_path) as store:
        prior = store.history(attempt.job)
        result = worker.dispatch(store, _RECORDED, lambda: None, command)
        assert result is not None, "Missing error"
        assert result.exit == 6, "Missed target mismatch"
    with read_ledger(tmp_path) as reader:
        assert reader.target_refusal(attempt.job) == attempt, "Lost refusal"
        assert reader.history(attempt.job) == (*prior, State.FAILED), "Wrong history"
    with ledger(tmp_path) as store:
        with pytest.raises(TransitionError):
            worker.dispatch(store, _RECORDED, lambda: _LIVE, command)
        assert not lifecycle.prune(store, attempt.job), "Removed active claim"
        stop = Stop("exit-code", "6", "b" * 32)
        assert owner.invocation, "Missing worker identity"
        for _ in range(2):
            assert supervision.finalize(store, attempt, owner.invocation, stop), "Stop"
        assert recover(store, attempt.job).state is State.FAILED, "Changed outcome"
        assert store.target_refusal(attempt.job) == attempt, "Lost final evidence"
        assert lifecycle.prune(store, attempt.job), "Retained finished claim"
        assert store.target_refusal(attempt.job) is None, "Leaked refusal"
    command.assert_not_called()


@pytest.mark.parametrize("stage", ["observer", "command"])
def test_forward_failure(
    tmp_path: Path, worker: target.TargetWorker, stage: str
) -> None:
    """Even the same failure instance from another boundary is not a guard verdict."""
    failure = target.guard(_RECORDED, lambda: None)
    assert failure is not None, "Missing fixture refusal"
    before = snapshot(tmp_path)
    sample = mock.Mock(return_value=failure if stage == "observer" else _LIVE)
    command = mock.Mock(return_value=failure)
    with ledger(tmp_path) as store:
        result = worker.dispatch(store, _RECORDED, sample, command)
    assert result is failure, "Reclassified error"
    assert command.call_count == int(stage == "command"), "Wrong dispatch count"
    assert snapshot(tmp_path) == before, "Misclassified refusal"


@pytest.mark.parametrize(
    "race",
    [(i, error) for i in (1, 2) for error in (None, OSError, TargetMismatchError)],
)
@pytest.mark.parametrize(
    "change",
    [
        "DELETE FROM controls",
        "UPDATE controls SET pruned=0",
        "UPDATE execution_modes SET mode=2",
        "UPDATE workers SET finalized=1",
        "INSERT INTO workers SELECT job,2,NULL,0,0,NULL,NULL FROM workers",
    ],
)
def test_race(
    tmp_path: Path,
    worker: target.TargetWorker,
    change: str,
    race: tuple[int, type[Exception] | None],
) -> None:
    """Each blocking sample can lose authority even on an exceptional return."""
    at, error = race
    snapshots = []
    calls = []

    def observe() -> target.Live:
        """Change the claim before returning a match or raising a mismatch.

        Returns
        -------
        Live
            The unchanged environment.

        Raises
        ------
        TargetMismatchError
            When the sample detects drift.
        OSError
            To model a failure after the selected change.
        """
        calls.append(True)
        if len(calls) == at:
            with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
                db.execute(change)
            snapshots.append(snapshot(tmp_path))
            if error is OSError:
                raise OSError
            if error is TargetMismatchError:
                raise TargetMismatchError
        return _LIVE

    command = mock.Mock()
    with ledger(tmp_path) as store, pytest.raises(TransitionError):
        worker.dispatch(store, _RECORDED, observe, command)
    assert len(calls) == at, "Read after losing ownership"
    assert snapshots == [snapshot(tmp_path)], "Recorded a stale verdict"
    command.assert_not_called()


@pytest.mark.parametrize("table", ["job_history", "target_refusals"])
def test_atomic_abort(tmp_path: Path, worker: target.TargetWorker, table: str) -> None:
    """Abort each insert independently after opening a validated writer."""
    command = mock.Mock()
    with ledger(tmp_path) as store:
        with closing(sqlite3.connect(tmp_path / "ledger.db")) as db:
            db.execute(
                f"CREATE TRIGGER refusal_fault AFTER INSERT ON {table} "
                "BEGIN SELECT RAISE(ABORT,'fault'); END"
            )
        before = snapshot(tmp_path)
        with pytest.raises(LedgerError):
            worker.dispatch(store, _RECORDED, lambda: None, command)
        assert snapshot(tmp_path) == before, "Partial receipt"
    command.assert_not_called()


def test_pending(tmp_path: Path, worker: target.TargetWorker) -> None:
    """No target classification can hide an earlier unresolved effect."""
    job = worker.owner.attempt.job
    with ledger(tmp_path) as store:
        with store.transaction():
            store.insert(Step(FIRST.step, job))
        advance(store, job, FIRST)
        before = snapshot(tmp_path)
        command = mock.Mock()
        with pytest.raises(TransitionError):
            worker.dispatch(store, _RECORDED, lambda: None, command)
    command.assert_not_called()
    assert snapshot(tmp_path) == before, "Unresolved work was hidden"


@pytest.mark.parametrize("path", _PATHS)
def test_single_disagreement(
    tmp_path: Path, worker: target.TargetWorker, path: str
) -> None:
    """Every independently generated drift must persist a refusal on the second read."""
    before = snapshot(tmp_path)
    changed = _change(_LIVE, path, "-changed")
    assert changed != _LIVE, "No drift"
    command = mock.Mock()
    read = mock.Mock(side_effect=[_LIVE, changed])
    with ledger(tmp_path) as store:
        result = worker.dispatch(store, _RECORDED, read, command)
    assert result is not None, "Missing drift"
    assert result.exit == 6, "Wrong policy classification"
    assert read.call_count == 2, "Omitted sample"
    command.assert_not_called()
    _assert_refused(tmp_path, worker, before)


@pytest.mark.parametrize("drift", [True, False])
def test_last_writer_race(
    tmp_path: Path, worker: target.TargetWorker, *, drift: bool
) -> None:
    """Revalidate after the final comparison and before either decision."""
    command = mock.Mock()
    calls = []
    before = []
    check = bootstrap.recheck

    def compare(identity: bootstrap.Identity, node: bootstrap.Observation) -> None:
        """Cancel during the last comparison after the observer has returned.

        Raises
        ------
        TargetMismatchError
            When the final comparison also uncovers drift.
        """
        check(identity, node)
        calls.append(node)
        if len(calls) == 2:
            with ledger(tmp_path) as other, other.transaction():
                other.request_cancel(worker.owner.attempt.job)
            before.append(snapshot(tmp_path))
            if drift:
                raise TargetMismatchError

    with (
        ledger(tmp_path) as store,
        mock.patch.object(bootstrap, "recheck", compare),
        pytest.raises(TransitionError),
    ):
        worker.dispatch(store, _RECORDED, lambda: _LIVE, command)
    assert before == [snapshot(tmp_path)], "Recorded after cancellation"
    command.assert_not_called()


def test_readback_failure(tmp_path: Path, worker: target.TargetWorker) -> None:
    """Failed readback must roll back both successful insertions."""
    before = snapshot(tmp_path)
    command = mock.Mock()
    with (
        ledger(tmp_path) as store,
        mock.patch.object(store, "target_refusal", return_value=None) as verify,
        pytest.raises(TransitionError),
    ):
        worker.dispatch(store, _RECORDED, mock.Mock(return_value=None), command)
    verify.assert_called_once_with(worker.owner.attempt.job)
    command.assert_not_called()
    assert snapshot(tmp_path) == before, "Partial classification"


def test_observer_error(tmp_path: Path, worker: target.TargetWorker) -> None:
    """An intact claim preserves the original observer exception."""
    before = snapshot(tmp_path)
    failure = OSError("observer unavailable")
    command = mock.Mock()
    with (
        ledger(tmp_path) as store,
        pytest.raises(OSError, match="observer unavailable") as raised,
    ):
        worker.dispatch(store, _RECORDED, mock.Mock(side_effect=failure), command)
    assert raised.value is failure, "Replaced observer exception"
    command.assert_not_called()
    assert snapshot(tmp_path) == before, "Recorded an observer failure as drift"
