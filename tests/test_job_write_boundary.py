"""Verify that the writer port refuses history that replay would reject."""

import typing as typ

import pytest

from khufu.adapters.ledger import ledger, read_ledger
from khufu.application.jobs import advance, recover
from khufu.domain import jobs as j
from khufu.domain.ledger import Digest, Event, EventKind, LedgerError
from tests.job_fixture import FIRST, JOB, STEP, enqueue, observed

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.ports.ledger import Ledger


def _write(store: Ledger, job: Digest, *changes: j.Change) -> None:
    """Write changes through the port alone, with matching events."""
    with store.transaction():
        for change in changes:
            if isinstance(change, j.State | j.RetryRequest):
                store.record(job, change, None)
                continue
            evidence = j.effect_event(job, change)
            store.insert(evidence)
            store.record(job, change, evidence.event)


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param((observed(j.Result.SUCCESS),), id="outcome without intent"),
        pytest.param((j.RetryRequest(STEP, FIRST.attempt),), id="retry without intent"),
        pytest.param((j.State.RUNNING,), id="repeated state"),
        pytest.param((FIRST, j.State.SUCCEEDED), id="success with open intent"),
    ],
)
def test_illegal_change(tmp_path: Path, changes: tuple[j.Change, ...]) -> None:
    """A direct write must leave the job recoverable when it breaks the relation."""
    with ledger(tmp_path) as store:
        enqueue(store)
        running = advance(store, JOB, j.State.RUNNING)
        with pytest.raises(j.TransitionError, match="illegal_transition"):
            _write(store, JOB, *changes)
        assert recover(store, JOB) == running, "Refused change reached history"
        assert not store.events(JOB), "Refused change left an event"
        advance(store, JOB, FIRST)
    with read_ledger(tmp_path) as reader:
        assert reader.history(JOB) == (j.State.RUNNING, FIRST), "Job stayed blocked"


def test_legal_batch(tmp_path: Path) -> None:
    """Each change in one transaction must build on the changes before it."""
    changes = (j.State.RUNNING, FIRST, observed(j.Result.SUCCESS), j.State.SUCCEEDED)
    with ledger(tmp_path) as store:
        enqueue(store)
        _write(store, JOB, *changes)
    with read_ledger(tmp_path) as reader:
        assert reader.history(JOB) == changes, "Batch lost or reordered changes"
        assert recover(reader, JOB).state is j.State.SUCCEEDED, "Batch not replayable"


def test_unknown_job(tmp_path: Path) -> None:
    """A change for an absent job must be refused before any insert."""
    with ledger(tmp_path) as store:
        enqueue(store)
        with pytest.raises(LedgerError, match=r"^unavailable job history$"):
            _write(store, Digest.of(b"absent"), j.State.RUNNING)
        assert not store.history(JOB), "Refusal changed another job"


def test_unclassified_evidence(tmp_path: Path) -> None:
    """Only the change's own event may still lack a history row."""
    stray = Event(Digest.of(b"stray"), STEP, EventKind.INTENT)
    with ledger(tmp_path) as store:
        enqueue(store)
        advance(store, JOB, j.State.RUNNING)
        with store.transaction():
            store.insert(stray)
        with pytest.raises(LedgerError, match=r"^unavailable job history$"):
            _write(store, JOB, FIRST)
        assert store.events(JOB) == (stray,), "Refusal changed the evidence"
