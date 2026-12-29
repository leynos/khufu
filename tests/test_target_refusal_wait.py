"""Observe a supervised refusal through independent CLI and SQLite clients."""

import contextlib
import json
import secrets
import sqlite3
import typing as typ
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger, read_ledger
from khufu.adapters.ledger_reader import SQLiteReader
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application import lifecycle, supervision, target
from khufu.application.jobs import advance
from khufu.domain import supervision as svc
from khufu.domain.jobs import State
from khufu.domain.ledger import LedgerError
from tests.rejected_effect import assert_rejected
from tests.test_jobs_commands import _call, _name
from tests.test_jobs_commands import job as job
from tests.test_jobs_commands import state as state
from tests.test_target_verification import _LIVE, _RECORDED

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.domain import jobs
    from khufu.domain import ledger as model


@pytest.fixture
def claimed(state: Path, job: model.Job) -> target.TargetWorker:
    """Claim the actual submitted identity in the CLI state directory.

    Returns
    -------
    target.TargetWorker
        The authorized worker with an unpredictable private invocation.
    """
    invocation = secrets.token_hex(16)
    attempt = svc.Attempt(job.job)
    worker = svc.Worker(attempt, invocation)
    seen = svc.Observation(
        svc.Load.PRESENT, svc.Activity.RUNNING, svc.Outcome.SUCCESS, invocation
    )
    with ledger(state) as store:
        with store.transaction():
            store.save_worker(worker)
        assert supervision.claim(store, attempt, invocation, seen), "Missing claim"
    return target.TargetWorker(worker, EnvironmentLocks(state), 0)


def _refuse(state: Path, claimed: target.TargetWorker) -> None:
    """Commit a refusal and a finalizer stop before returning to the waiter."""
    owner = claimed.owner
    assert owner.invocation, "Missing invocation"
    command = mock.Mock()
    with ledger(state) as store:
        result = claimed.dispatch(store, _RECORDED, lambda: None, command)
        assert result is not None, "Missing response"
        assert result.exit == 6, "Missing refusal"
        stop = svc.Stop("exit-code", "6", "b" * 32)
        assert supervision.finalize(store, owner.attempt, owner.invocation, stop), (
            "svc.Stop"
        )
    command.assert_not_called()


def _wait(job: model.Job, owner: svc.Worker) -> None:
    """Require the public refusal and bounded output without the invocation."""
    name = _name(job)
    result = _call(6, "jobs", "get", name, "--wait-timeout", "1s", "--json")
    error = result["error"]
    assert error["code"] == "TARGET_MISMATCH", "Wrong failure classification"
    assert error["job_id"] == name, "Wrong job"
    document = json.dumps(result)
    assert len(document.encode()) < 1024, "Unbounded refusal"
    assert owner.invocation, "Missing canary"
    assert owner.invocation not in document, "Leaked invocation"


def test_reopen(state: Path, job: model.Job, claimed: target.TargetWorker) -> None:
    """Plain reads retain successful retrieval after worker finalization."""
    _refuse(state, claimed)
    result = _call(0, "jobs", "get", _name(job))
    assert result["result"] == {"state": "failed"}, "Wrong job state"
    _wait(job, claimed.owner)


def test_late_commit(state: Path, job: model.Job, claimed: target.TargetWorker) -> None:
    """A waiter releases its previous snapshot before sleeping."""
    clock = mock.Mock()
    clock.monotonic.return_value = 0

    def finish(_: float) -> None:
        """Publish the refusal on the first sleep only."""
        assert clock.sleep.call_count == 1, "Stale snapshot"
        _refuse(state, claimed)

    clock.sleep.configure_mock(side_effect=finish)
    with mock.patch("khufu.cli.jobs.SYSTEM_CLOCK", clock):
        _wait(job, claimed.owner)
    clock.sleep.assert_called_once()


def test_prune_during_poll(
    state: Path, job: model.Job, claimed: target.TargetWorker
) -> None:
    """Pruning between queries cannot turn a refusal into ordinary failure."""
    _refuse(state, claimed)
    history = SQLiteReader.history
    pruned = False

    def prune(reader: SQLiteReader, identity: model.Digest) -> tuple[jobs.Change, ...]:
        """Commit removal through another connection after replay input is read.

        Returns
        -------
        tuple[jobs.Change, ...]
            History from the original reader.
        """
        nonlocal pruned
        changes = history(reader, identity)
        if not pruned:
            pruned = True
            with ledger(state) as store:
                assert lifecycle.prune(store, identity), "Did not prune"
        return changes

    with mock.patch.object(SQLiteReader, "history", prune):
        _wait(job, claimed.owner)
    _call(4, "jobs", "get", _name(job))


@pytest.mark.parametrize("stage", ["observer", "command"])
def test_same_exit(
    state: Path, job: model.Job, claimed: target.TargetWorker, stage: str
) -> None:
    """An ordinary failure remains exit seven even if its cause used six."""
    failure = target.guard(_RECORDED, lambda: None)
    assert failure is not None, "Missing failure fixture"
    sample = failure if stage == "observer" else _LIVE
    command = mock.Mock(return_value=failure)
    with ledger(state) as store:
        result = claimed.dispatch(store, _RECORDED, lambda: sample, command)
        assert result is failure, "Changed failure"
        advance(store, job.job, State.FAILED)
    assert command.call_count == int(stage == "command"), "Wrong dispatch count"
    reply = _call(7, "jobs", "get", _name(job), "--wait")
    assert reply["error"]["code"] == "JOB_FAILED", "Inferred a refusal"


@pytest.mark.parametrize("wait", [(), ("--wait-timeout", "1ms")])
def test_inconsistent(
    state: Path, job: model.Job, claimed: target.TargetWorker, wait: tuple[str, ...]
) -> None:
    """A retained refusal for an active job is corrupt even for a plain read."""
    with ledger(state) as store, store.transaction():
        store.save_target_refusal(claimed.owner)
    reply = _call(6, "jobs", "get", _name(job), *wait)
    assert reply["error"]["code"] == "JOB_STORAGE", "Accepted inconsistent evidence"


def test_reconciled_failure(
    state: Path, job: model.Job, claimed: target.TargetWorker
) -> None:
    """A failure from reconciliation cannot establish a pre-dispatch refusal."""
    with ledger(state) as store:
        for step in (State.INTERRUPTED, State.RECONCILING, State.FAILED):
            advance(store, job.job, step)
        with store.transaction():
            store.save_target_refusal(claimed.owner)
    reply = _call(6, "jobs", "get", _name(job), "--wait")
    assert reply["error"]["code"] == "JOB_STORAGE", "Misclassified reconciliation"


def test_invalid_history(
    state: Path, job: model.Job, claimed: target.TargetWorker
) -> None:
    """A lost running transition must not leak a domain replay exception."""
    _refuse(state, claimed)
    with contextlib.closing(sqlite3.connect(state / "ledger.db")) as db, db:
        db.execute("DELETE FROM job_history WHERE action='running'")
    reply = _call(6, "jobs", "get", _name(job))
    assert reply["error"]["code"] == "JOB_STORAGE", "Replayed invalid history"


def test_snapshot_unavailable(state: Path, job: model.Job) -> None:
    """A closed connection fails before entering the reader's snapshot."""
    with read_ledger(state) as reader:
        assert reader.history(job.job) == (), "Expected initial state"
    with pytest.raises(LedgerError, match="observation"):
        assert_rejected(reader.observation(), "Entered a closed snapshot")
