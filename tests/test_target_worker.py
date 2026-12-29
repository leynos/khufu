"""Check the real lock and worker ledger around controlled target dispatch."""

import dataclasses as dc
import typing as typ
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger, read_ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application import target as verification
from khufu.domain import bootstrap as b
from khufu.domain import identity_codec as codec
from khufu.domain.jobs import State, TransitionError
from khufu.ports.mutation_lock import LockBusyError
from khufu.schemas.envelope import Failure
from tests.rejected_effect import assert_rejected
from tests.submission_fixture import ENV, snapshot
from tests.test_identity_codec import _changes
from tests.test_job_controls import queued as queued
from tests.test_job_controls import running as running
from tests.test_target_verification import _LIVE, _RECORDED

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.domain.supervision import Worker


@pytest.fixture
def worker(tmp_path: Path, running: Worker) -> verification.TargetWorker:
    """Bind the existing durable claim to an immediate lock deadline.

    Returns
    -------
    verification.TargetWorker
        The controlled worker for this private ledger.
    """
    return verification.TargetWorker(running, EnvironmentLocks(tmp_path), 0)


def _assert_refused(
    path: Path, worker: verification.TargetWorker, before: tuple[str, ...]
) -> None:
    """Compare every persisted row except the two new refusal records."""
    attempt = worker.owner.attempt
    with read_ledger(path) as reader:
        assert reader.target_refusal(attempt.job) == attempt, "Missing attempt"
        assert reader.history(attempt.job)[-1] is State.FAILED, "Missing failure"
    after = snapshot(path)
    additions = set(after).difference(before)
    assert len(additions) == 2, "Unexpected writes"
    assert all(row in after for row in before), "Lost earlier evidence"
    for table in ("job_history", "target_refusals"):
        assert any(f'INSERT INTO "{table}"' in row for row in additions), "Wrong writes"


def test_exclusion(tmp_path: Path, worker: verification.TargetWorker) -> None:
    """An independent descriptor cannot enter at either sample or dispatch."""
    other = EnvironmentLocks(tmp_path)
    order = []

    def competing_writer(stage: str) -> None:
        """Check exclusion via a different open file description."""
        with pytest.raises(LockBusyError):
            assert_rejected(other.hold(ENV, 0), "unlocked target")
        order.append(stage)

    def sample() -> verification.Live:
        """Read the fixed sample under contention.

        Returns
        -------
        verification.Live
            Controlled authenticated observations.
        """
        competing_writer("observe")
        return _LIVE

    def apply(target: verification.Recorded) -> None:
        """Check that the admitted operation receives the original identity."""
        assert target is _RECORDED, "Reconstructed target"
        competing_writer("apply")

    with ledger(tmp_path) as store:
        result = worker.dispatch(store, _RECORDED, sample, apply)
        assert result is None, "Current target refused"
    with other.hold(ENV, 0):
        assert order == ["observe", "observe", "apply"], "Wrong effect window"


@pytest.mark.parametrize("at", [0, 1])
def test_locked_drift(
    tmp_path: Path, worker: verification.TargetWorker, at: int
) -> None:
    """Neither sample may drift before a controlled mutation."""
    before = snapshot(tmp_path)
    read = mock.Mock(
        side_effect=[_LIVE] * at + [dc.replace(_LIVE, fingerprint="stale"), _LIVE]
    )
    command = mock.Mock()
    with ledger(tmp_path) as store:
        result = worker.dispatch(store, _RECORDED, read, command)
    command.assert_not_called()
    assert isinstance(result, Failure), "Expected refusal"
    assert result.exit == 6, "Wrong refusal"
    assert read.call_count == at + 1, "Continued after mismatch"
    _assert_refused(tmp_path, worker, before)


def test_wrong_environment(tmp_path: Path, worker: verification.TargetWorker) -> None:
    """A claim for another environment cannot even start a target inspection."""
    before = snapshot(tmp_path)
    identity = _RECORDED.identity
    request = dc.replace(identity.request, environment_id="other")
    wrong = dc.replace(_RECORDED, identity=dc.replace(identity, request=request))
    never = mock.Mock(side_effect=AssertionError("foreign operation"))
    with ledger(tmp_path) as store:
        result = worker.dispatch(store, wrong, never, never)
    assert isinstance(result, Failure), "Expected refusal"
    assert result.exit == 6, "Foreign job admitted"
    _assert_refused(tmp_path, worker, before)


@pytest.mark.parametrize("after", [0, 1, 2])
def test_cancel_before_effect(
    tmp_path: Path, worker: verification.TargetWorker, after: int
) -> None:
    """A cancellation committed during observation must preclude dispatch."""
    samples = []

    def cancel() -> None:
        """Commit cancellation through an independent connection."""
        with ledger(tmp_path) as writer, writer.transaction():
            writer.request_cancel(worker.owner.attempt.job)

    def observe() -> verification.Live:
        """Introduce cancellation at the requested sample.

        Returns
        -------
        verification.Live
            Otherwise matching evidence.
        """
        samples.append(_LIVE)
        if len(samples) == after:
            cancel()
        return _LIVE

    if not after:
        cancel()
    command = mock.Mock()
    with ledger(tmp_path) as store, pytest.raises(TransitionError):
        worker.dispatch(store, _RECORDED, observe, command)
    command.assert_not_called()
    assert len(samples) == after, "Checked beyond cancellation"


def test_contended(tmp_path: Path, worker: verification.TargetWorker) -> None:
    """A busy environment and a replaced claim each prevent observation."""
    never = mock.Mock(side_effect=AssertionError("unexpected work"))
    with ledger(tmp_path) as store:
        with worker.locks.hold(ENV, 0), pytest.raises(LockBusyError):
            worker.dispatch(store, _RECORDED, never, never)
        wrong = dc.replace(worker.owner, invocation="b" * 32)
        with pytest.raises(TransitionError):
            dc.replace(worker, owner=wrong).dispatch(store, _RECORDED, never, never)


def test_interrupted_effect(tmp_path: Path, worker: verification.TargetWorker) -> None:
    """Propagate the uncertain outcome and release exclusion without replay."""
    effect = mock.Mock(side_effect=InterruptedError)
    with ledger(tmp_path) as store, pytest.raises(InterruptedError):
        worker.dispatch(store, _RECORDED, lambda: _LIVE, effect)
    with EnvironmentLocks(tmp_path).hold(ENV, 0):
        effect.assert_called_once_with(_RECORDED)


def test_decoded_admission(tmp_path: Path, worker: verification.TargetWorker) -> None:
    """A decoded receipt may reach one controlled command after two fresh reads."""
    identity = codec.decode(codec.encode(_RECORDED.identity))
    target = dc.replace(_RECORDED, identity=identity)
    read = mock.Mock(return_value=_LIVE)
    command = mock.Mock(return_value=None)
    with ledger(tmp_path) as store:
        result = worker.dispatch(store, target, read, command)
    assert result is None, "Decoded identity was refused"
    assert read.call_count == 2, "Skipped a live observation"
    command.assert_called_once_with(target)
    assert command.call_args.args[0] is target, "Substituted dispatch target"


@pytest.mark.parametrize(
    "replacement",
    _changes(),
    ids=["node", "engine", "image", "manifest", "endpoint", "ca", "uid"],
)
def test_decoded_replacement(
    tmp_path: Path, worker: verification.TargetWorker, replacement: b.Observation
) -> None:
    """A coherent replacement between samples cannot authorize an effect."""
    identity = codec.decode(codec.encode(_RECORDED.identity))
    target = dc.replace(_RECORDED, identity=identity)
    changed = dc.replace(_LIVE, node=replacement)
    assert changed.environment_id == identity.request.environment_id, "Changed name"
    assert changed.fingerprint == identity.request.fingerprint, "Changed plan"
    before = snapshot(tmp_path)
    refused = verification.guard(target, lambda: changed)
    assert isinstance(refused, Failure), "Guard admitted a replacement"
    assert refused.exit == 6, "Unexpected guard classification"
    read = mock.Mock(side_effect=[_LIVE, changed])
    command = mock.Mock(return_value=None)
    with ledger(tmp_path) as store:
        result = worker.dispatch(store, target, read, command)
    assert result == refused, "Worker lost the guard failure"
    assert read.call_count == 2, "Did not reach replacement"
    command.assert_not_called()
    _assert_refused(tmp_path, worker, before)
