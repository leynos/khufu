"""Reopen creation evidence before a different worker verifies a controlled target."""

import dataclasses as dc
import sqlite3
import typing as typ
from contextlib import closing
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger, read_ledger
from khufu.application import readiness
from khufu.application.submission import submit
from khufu.application.target import Recorded, TargetWorker
from khufu.domain import ledger as m
from khufu.domain.jobs import TransitionError
from khufu.domain.submission import Receipt
from khufu.domain.supervision import Attempt
from khufu.schemas.envelope import Failure
from tests.submission_fixture import MANAGER, REQUEST, snapshot
from tests.test_bootstrap import _ORIGIN
from tests.test_creation_readiness import _complete, _start
from tests.test_identity_codec import _changes
from tests.test_job_controls import running as running
from tests.test_target_verification import _LIVE, _RECORDED
from tests.test_target_worker import _assert_refused
from tests.test_target_worker import worker as worker

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.application.target import Live


@pytest.fixture
def creation_id(tmp_path: Path) -> m.Digest:
    """Create readiness and insert a newer unrelated job before reopening.

    Returns
    -------
    m.Digest
        The originating job, independent of insertion order.
    """
    with ledger(tmp_path) as store:
        work = _start(store)
        identity = _complete(tmp_path, work)
        assert identity == _RECORDED.identity, "Unexpected creation"
        other = _start(store, "unrelated")
        sample = _changes()[-1]
        container = "1" * 64
        decoy = dc.replace(
            sample,
            container=container,
            admin=dc.replace(sample.admin, container=container),
            port=41444,
            client=dc.replace(
                sample.client,
                context="kind-unrelated",
                endpoint="https://127.0.0.1:41444",
            ),
        )
        origin = dc.replace(_ORIGIN, created_container=container)
        later = _complete(tmp_path, other, before=origin, samples=(decoy, decoy))
        assert later != identity, "Indistinguishable targets"
        assert other.owner.attempt.job != work.owner.attempt.job, "Replayed creation"
        assert readiness.read(store, other.owner.attempt.job) == later, "Missing decoy"
        return work.owner.attempt.job


@pytest.fixture
def target(creation_id: m.Digest, worker: TargetWorker) -> TargetWorker:
    """Ensure the target is distinct from the original creation.

    Returns
    -------
    TargetWorker
        The target job with its own supervised claim.
    """
    assert worker.owner.attempt.job != creation_id, "Reused creation claim"
    return worker


def _recorded(root: Path, job: m.Digest) -> Recorded:
    """Read the exact receipt without holding a transaction over observation.

    Returns
    -------
    Recorded
        Verified identity paired with an independently supplied client path.
    """
    with ledger(root) as store, store.transaction():
        identity = readiness.verified(store, job)
    return Recorded(identity, _RECORDED.kubeconfig)


def test_matching(tmp_path: Path, creation_id: m.Digest, target: TargetWorker) -> None:
    """Only two matching samples may precede the controlled command."""
    before = snapshot(tmp_path)
    recorded = _recorded(tmp_path, creation_id)
    calls = mock.Mock()
    samples = [_LIVE, dc.replace(_LIVE)]
    calls.attach_mock(mock.Mock(side_effect=samples), "observe")
    calls.attach_mock(mock.Mock(return_value=None), "command")
    with ledger(tmp_path) as store:
        result = target.dispatch(store, recorded, calls.observe, calls.command)
    assert result is None, "Refused valid handover"
    assert calls.mock_calls == [
        mock.call.observe(),
        mock.call.observe(),
        mock.call.command(_RECORDED),
    ], "Changed dispatch order or target"
    assert snapshot(tmp_path) == before, "Unexpected write"


@pytest.fixture
def queued(tmp_path: Path, creation_id: m.Digest) -> Attempt:
    """Submit against the existing environment without registering it again.

    Returns
    -------
    Attempt
        First attempt at a new run.
    """
    with ledger(tmp_path) as store:
        with store.transaction():
            store.insert(REQUEST.plan)
        receipt = submit(store, REQUEST, MANAGER, MANAGER)
        assert isinstance(receipt, Receipt), "Missing run"
        assert receipt.created, "Replayed run"
        assert receipt.job.job != creation_id, "Run replayed creation"
        return Attempt(receipt.job.job)


@pytest.mark.parametrize("fault", ["environment", "path", "marker"])
def test_mismatch(
    tmp_path: Path, creation_id: m.Digest, target: TargetWorker, fault: str
) -> None:
    """Preserve creation and append only the failed step and exact refusal."""
    recorded = _recorded(tmp_path, creation_id)
    samples = []
    match fault:
        case "environment":
            wrong = dc.replace(recorded.identity.request, environment_id="unrelated")
            recorded = dc.replace(
                recorded, identity=dc.replace(recorded.identity, request=wrong)
            )
        case "path":
            samples = [dc.replace(_LIVE, kubeconfig="/other/kubeconfig")]
        case _:
            samples = [_LIVE, dc.replace(_LIVE, node=_changes()[-1])]
    before = snapshot(tmp_path)
    observe = mock.Mock(side_effect=samples or AssertionError("Foreign observation"))
    command = mock.Mock(return_value=None)
    with ledger(tmp_path) as store:
        result = target.dispatch(store, recorded, observe, command)
    assert isinstance(result, Failure), "Missing mismatch"
    assert result.exit == 6, "Unexpected failure"
    assert observe.call_count == len(samples), "Wrong observation count"
    command.assert_not_called()
    _assert_refused(tmp_path, target, before)


def test_missing_inventory(
    tmp_path: Path, creation_id: m.Digest, target: TargetWorker
) -> None:
    """An intact readiness row alone must never authorize the second job."""
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
        db.execute("PRAGMA foreign_keys=OFF")
        delete = "DELETE FROM inventories WHERE environment = ?"
        assert db.execute(delete, (REQUEST.plan.environment.value,)).rowcount == 1, (
            "Fault missed"
        )
        remaining = db.execute("SELECT COUNT(*) FROM inventories").fetchone()
        assert remaining == (1,), "Damaged decoy"
    before = snapshot(tmp_path)
    observe = mock.Mock(return_value=_LIVE)
    command = mock.Mock(return_value=None)
    with ledger(tmp_path) as store, pytest.raises(m.LedgerReferenceError):
        target.dispatch(store, _recorded(tmp_path, creation_id), observe, command)
    observe.assert_not_called()
    command.assert_not_called()
    assert snapshot(tmp_path) == before, "Modified damaged ledger"


def test_cancel(tmp_path: Path, creation_id: m.Digest, target: TargetWorker) -> None:
    """Cancellation during the final observation must win over marker drift."""
    job = target.owner.attempt.job
    recorded = _recorded(tmp_path, creation_id)
    samples = []

    def observe() -> Live:
        """Commit a cancellation through a second connection during sampling.

        Returns
        -------
        Live
            The changed marker only after cancellation commits.
        """
        samples.append(_LIVE)
        if len(samples) == 1:
            return _LIVE
        with ledger(tmp_path) as writer, writer.transaction():
            writer.request_cancel(job)
        return dc.replace(_LIVE, node=_changes()[-1])

    before = snapshot(tmp_path)
    command = mock.Mock(return_value=None)
    with ledger(tmp_path) as store, pytest.raises(TransitionError):
        target.dispatch(store, recorded, observe, command)
    command.assert_not_called()
    assert len(samples) == 2, "Missed cancellation barrier"
    with read_ledger(tmp_path) as reader:
        assert reader.cancelling(job), "Cancellation lost"
        assert reader.target_refusal(job) is None, "Refusal displaced cancellation"
    after = snapshot(tmp_path)
    changed = set(before).symmetric_difference(after)
    assert len(changed) == 2, "Expected exactly one control update"
    for row in changed:
        assert row.startswith('INSERT INTO "controls"'), "Changed unrelated record"
        assert job.value.hex().upper() in row, "Cancelled wrong job"
