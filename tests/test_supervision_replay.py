"""Recovery across an unrecorded intent and an overlapping loss observation."""

import json
import secrets
import typing as typ
from unittest import mock

import pytest

from khufu.adapters.commands import supervision as adapter
from khufu.adapters.ledger import ledger
from khufu.application.jobs import advance, recover
from khufu.application.lifecycle import cancel
from khufu.application.submission import submit
from khufu.application.supervision import Supervision, claim, supervise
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
from tests.supervision_diagnostics import check_event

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
    sink = mock.Mock()
    with ledger(tmp_path) as store:
        result = Supervision(sink).supervise(store, host, REQUEST, MANAGER)
    check_event(sink, expected.name, "inspect", expected.name.lower())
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
        sink = mock.Mock()
        result = Supervision(sink).supervise(store, host, REQUEST, MANAGER)
        check_event(sink, "STALE_INSPECTION", "inspect", "unknown")
        assert result is Verdict.UNKNOWN, "Stale ownership reported an orphan"
        assert store.worker(committed.job) == worker, "Replaced concurrent receipt"
        assert store.history(committed.job) == (State.RUNNING,), "Claim changed"
    host.inspect.assert_called_once_with(committed)
    host.start.assert_not_called()


@pytest.mark.parametrize(
    ("reply", "reason", "state"),
    [
        (svc.Start.DENIED, "ACCESS_DENIED", "denied"),
        (svc.Start.INVALID, "LOCAL_ARGUMENT", "invalid"),
        (svc.Start.UNCERTAIN, "NO_REPLY", "uncertain"),
        (svc.Start.MANAGER_EXIT, "MANAGER_EXIT", "uncertain"),
        (svc.Start.INVALID_RECEIPT, "INVALID_RECEIPT", "uncertain"),
    ],
)
def test_launch_observation(
    tmp_path: Path, reply: svc.Start, reason: str, state: str
) -> None:
    """A failed diagnostic cannot invent a denial or prevent a durable one."""
    failure = OSError("private handler failure")
    sink = mock.Mock(emit=mock.Mock(side_effect=failure))
    host = _observer(mock.Mock(return_value=_ABSENT))
    host.start.return_value = reply
    expected = {
        svc.Start.DENIED: Verdict.DENIED,
        svc.Start.INVALID: Verdict.STOPPED,
    }.get(reply, Verdict.UNKNOWN)
    with ledger(tmp_path) as store:
        seed(store)
        result = Supervision(sink).supervise(store, host, REQUEST, MANAGER)
        assert result is expected, "Handler changed the launch outcome"
        assert supervise(store, host, REQUEST, MANAGER) is expected, "Replay changed"
    host.start.assert_called_once()
    if expected is Verdict.UNKNOWN:
        assert sink.emit.call_count == 2, "Missing reconciliation"
        assert '"reason":"UNKNOWN"' in sink.emit.call_args.args[0], "Wrong verdict"
    event = json.loads(sink.emit.call_args_list[0].args[0])
    expected_fields = {
        "operation": "start",
        "attempt": 1,
        "state": state,
        "reason": reason,
    }
    assert event == {"message": "supervision", "fields": expected_fields}, (
        "Wrong launch observation"
    )


def test_noisy_launch(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Only bounded metadata reaches a rejecting sink even for noisy errors."""
    canary = secrets.token_hex(16)
    host = _observer(mock.Mock(return_value=_ABSENT))
    services = adapter.UserServices(tmp_path / canary)
    response = mock.Mock(exit_code=1, stderr=canary, stdout=canary)
    sink = mock.Mock()
    sink.emit.return_value = False
    with (
        ledger(tmp_path) as store,
        mock.patch.object(host, "start", wraps=services.start),
        mock.patch.object(adapter, "_run", return_value=response) as invoke,
    ):
        seed(store)
        result = Supervision(sink).supervise(store, host, REQUEST, MANAGER)
    invoke.assert_awaited_once()
    assert result is Verdict.UNKNOWN, "Rejected observation changed outcome"
    launch, inspection = sink.emit.call_args_list
    assert '"reason":"MANAGER_EXIT"' in launch.args[0], "Wrong launch classification"
    assert '"reason":"UNKNOWN"' in inspection.args[0], "Unknown suppressed"
    assert canary not in launch.args[0] + inspection.args[0], "Raw data at handler"
    output = capsys.readouterr()
    assert not output.out, "Diagnostic reached machine stdout"
    assert not output.err, "Diagnostic reached machine stderr"


def test_unsupported_path_replay(tmp_path: Path) -> None:
    """A rejected local path cannot strand a job or dispatch a service."""
    directory = tmp_path / "private state"
    directory.mkdir(mode=0o700)
    directory.chmod(0o700)
    services = adapter.UserServices(directory)
    host = _observer(mock.Mock(return_value=_ABSENT))
    sink = mock.Mock()
    with (
        mock.patch.object(host, "start", wraps=services.start) as start,
        mock.patch.object(adapter, "_run") as invoke,
    ):
        with ledger(directory) as store:
            seed(store)
            first = Supervision(sink).supervise(store, host, REQUEST, MANAGER)
        with ledger(directory) as reader:
            replay = supervise(reader, host, REQUEST, MANAGER)
            (attempt,) = start.call_args.args
            assert reader.history(attempt.job) == (
                State.INTERRUPTED,
                State.RECONCILING,
                State.FAILED,
            ), "Local refusal stranded the job"
            assert reader.worker(attempt.job) == Worker(attempt), "Invented ownership"
    check_event(sink, "LOCAL_ARGUMENT", "start", "invalid")
    assert first is replay is Verdict.STOPPED, "Refusal not durable"
    start.assert_called_once()
    invoke.assert_not_awaited()


@pytest.mark.parametrize("change", ["receipt", "state"])
def test_obsolete_local_failure(tmp_path: Path, change: str) -> None:
    """A competing writer wins if either job state or receipt has changed."""
    host = _observer(mock.Mock(return_value=None))

    def reject(attempt: Attempt) -> svc.Start:
        """Interleave a committed change before the local refusal returns.

        Returns
        -------
        svc.Start
            Definite failure of this launch only.
        """
        with ledger(tmp_path) as writer:
            if change == "receipt":
                with writer.transaction():
                    writer.save_worker(Worker(attempt, _ACTIVE.invocation))
            else:
                advance(writer, attempt.job, State.INTERRUPTED)
        return svc.Start.INVALID

    with (
        ledger(tmp_path) as store,
        mock.patch.object(host, "start", side_effect=reject) as start,
    ):
        seed(store)
        result = supervise(store, host, REQUEST, MANAGER)
        assert result is Verdict.UNKNOWN, "Unavailable inspection trusted"
        (attempt,) = start.call_args.args
        expected = () if change == "receipt" else (State.INTERRUPTED,)
        assert store.history(attempt.job) == expected, "Stale failure changed job"
        identity = _ACTIVE.invocation if change == "receipt" else None
        assert store.worker(attempt.job) == Worker(attempt, identity), "Lost receipt"


@pytest.mark.parametrize("reply", [svc.Start.UNCERTAIN, svc.Accepted("0" * 32)])
def test_unverified_launch(tmp_path: Path, reply: svc.Start | svc.Accepted) -> None:
    """Uncertain replies cannot mint a denial or a new attempt."""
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


def test_cancel_during_start(tmp_path: Path) -> None:
    """A missing unit cannot settle cancellation before the start reply."""
    stop = mock.Mock()
    states: list[State] = []

    def start(attempt: Attempt) -> svc.Accepted:
        """Cancel from an independent writer before returning the receipt.

        Returns
        -------
        svc.Accepted
            A late manager acknowledgement of the reserved attempt.
        """
        with ledger(tmp_path) as other:
            assert other.worker(attempt.job) == Worker(attempt), "No reservation"
            states.append(cancel(other, attempt.job, stop, inspect=lambda _: _ABSENT))
            assert other.cancelling(attempt.job), "Cancellation was lost"
        return svc.Accepted(_ACTIVE.invocation)

    host = _observer(mock.Mock(return_value=_ACTIVE))
    host.start = mock.Mock(side_effect=start)
    with ledger(tmp_path) as store:
        seed(store)
        verdict = supervise(store, host, REQUEST, MANAGER)
        host.start.assert_called_once()
        attempt = host.start.call_args.args[0]
        stop.assert_not_called()
        assert states == [State.QUEUED], "Premature cancellation"
        assert verdict is Verdict.UNKNOWN, "Start treated as settled"
        worker = Worker(attempt, _ACTIVE.invocation)
        assert store.worker(attempt.job) == worker, "Late receipt lost"
        assert store.cancelling(attempt.job), "Late reply cleared cancellation"
        assert not store.history(attempt.job), "Premature terminal transition"
        assert not claim(store, attempt, _ACTIVE.invocation, _ACTIVE), "Claim accepted"
        assert store.history(attempt.job) == (State.CANCELLED,), "Wrong final history"
