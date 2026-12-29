"""Keep interrupted creation outside generic deployment recovery."""

import dataclasses as dc
import json
import typing as typ
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger, read_ledger
from khufu.application import creation_job as creation
from khufu.application import lifecycle, readiness, supervision
from khufu.application.jobs import recover
from khufu.domain import jobs
from khufu.domain import ledger as m
from khufu.domain.supervision import Stop
from tests.test_creation_recovery import _claim
from tests.test_creation_scope import _remove_creation_rows
from tests.test_creation_submission import _deny

if typ.TYPE_CHECKING:
    from pathlib import Path


def _interrupt(path: Path, variant: str) -> tuple[m.Job, jobs.Intent]:
    """Finalize a timeout between committing intent and receiving a reply.

    Returns
    -------
    tuple[m.Job, jobs.Intent]
        Original job and the exact durable declaration.
    """
    with ledger(path) as store:
        owner = _claim(store, "running")
        work = creation.reconstruct(store, owner)
        job = store.lookup(m.Job, owner.attempt.job)
        assert job is not None, "Missing creation job"
        intent = readiness.intent(job, work.key)
        if variant == "observer-only":
            intent = dc.replace(intent, step=m.Digest.of(b"deploy"))
        if variant == "step-only":
            intent = dc.replace(intent, observer=m.Digest.of(b"deploy.exit"))
        if variant in {"step-only", "observer-only"}:
            with mock.patch.object(readiness, "intent", return_value=intent):
                creation._begin(store, work, job)
        else:
            creation._begin(store, work, job)
        assert recover(store, job.job).attempts == (jobs.Attempt(intent),), "Not open"
        stop = Stop("timeout", "KILL", "c" * 32)
        assert supervision.finalize(
            store, owner.attempt, owner.invocation or "", stop
        ), "Lost timeout"
    return job, intent


@pytest.mark.parametrize("variant", ["intact", "missing", "step-only", "observer-only"])
@pytest.mark.parametrize("result", [jobs.Result.SUCCESS, jobs.Result.FAILURE])
def test_unresolved_creation(tmp_path: Path, variant: str, result: jobs.Result) -> None:
    """A matching generic observation cannot release a creation reservation."""
    job, intent = _interrupt(tmp_path, variant)
    if variant == "missing":
        _remove_creation_rows(tmp_path, expected_readiness=0)
    change = jobs.Observation(intent.step, intent.attempt, result, m.Digest.of(b"seen"))
    observer = mock.Mock(return_value=change)
    with ledger(tmp_path) as store:
        events = store.events(job.job)
        assert len(events) == 1, "Expected only the intent"
        history = store.history(job.job)
        assert history[-1] is jobs.State.INTERRUPTED, "Missing interruption"
        interrupted = jobs.Attempt(intent, jobs.Phase.NEEDS_RECONCILIATION)
        assert recover(store, job.job).attempts == (interrupted,), "Wrong phase"
    _resume_twice(tmp_path, job, observer, result)
    with ledger(tmp_path) as store:
        assert store.events(job.job) == events, "Appended outcome"
        assert store.history(job.job) == (
            *history,
            jobs.State.RECONCILING,
            jobs.State.INDETERMINATE,
        ), "Unexpected change"
        pending = jobs.Attempt(intent, jobs.Phase.INDETERMINATE)
        assert recover(store, job.job).attempts == (pending,), "Lost attempt"
        with store.transaction():
            assert not store.creation_facts(job).has_readiness, "Published readiness"
        rival = _claim(store, "running", m.Digest.of(b"rival"))
        _deny(store, tmp_path, creation.reconstruct(store, rival), jobs.TransitionError)
        assert not recover(store, rival.attempt.job).attempts, "Reserved rival"


def test_rolled_back_hold(tmp_path: Path) -> None:
    """Losing the writer after recording the hold must leave the sink silent."""
    job, _ = _interrupt(tmp_path, "intact")
    sink = mock.Mock()
    checks = lifecycle.Observers(sink=sink)
    with ledger(tmp_path) as store:
        record = store.record

        def abort(
            identity: m.Digest, change: jobs.Change, event: m.Digest | None
        ) -> None:
            """Interrupt the real transaction immediately after its last write.

            Raises
            ------
            InterruptedError
                Before the hold commits.
            """
            record(identity, change, event)
            if change is jobs.State.INDETERMINATE:
                raise InterruptedError

        with mock.patch.object(store, "record", abort), pytest.raises(InterruptedError):
            lifecycle.resume(store, job, observers=checks)
    with read_ledger(tmp_path) as reader:
        assert reader.history(job.job)[-1] is jobs.State.RECONCILING, "Hold survived"
    sink.emit.assert_not_called()


def _resume_twice(
    tmp_path: Path, job: m.Job, observer: mock.Mock, result: jobs.Result
) -> None:
    """Verify publication on commit and silence when reopening a held job."""
    committed: list[jobs.Change] = []

    def reject(message: str) -> bool:
        """Observe the committed hold before rejecting the diagnostic.

        Returns
        -------
        bool
            False when the handler refuses the event.

        Raises
        ------
        OSError
            When the handler fails instead.
        """
        with read_ledger(tmp_path) as reader:
            committed.append(reader.history(job.job)[-1])
        if result is jobs.Result.FAILURE:
            raise OSError("offline")
        return False

    sink = mock.Mock(emit=mock.Mock(side_effect=reject))
    checks = lifecycle.Observers(observe=observer, sink=sink)
    for _ in range(2):
        with ledger(tmp_path) as store:
            state = lifecycle.resume(store, job, observers=checks)
            sink.emit.assert_called_once()
            assert committed == [jobs.State.INDETERMINATE], "Reported before commit"
            observer.assert_not_called()
            assert state is jobs.State.INDETERMINATE, "False settlement"
            assert not lifecycle.prune(store, job.job), "Pruned unresolved attempt"
    (message,) = sink.emit.call_args.args
    assert len(message.encode()) <= 128, "Unbounded hold diagnostic"
    assert json.loads(message) == {
        "message": "creation",
        "fields": {"phase": "reconciliation", "outcome": "held_pending_readiness"},
    }, "Unexpected hold fields"
