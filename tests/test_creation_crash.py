"""Bounded subprocess checks for interrupted creation writers."""

import multiprocessing
import os
import signal
import time
import typing as typ
from contextlib import closing
from unittest import mock

import pytest

from khufu.adapters import ledger as adapter
from khufu.adapters.ledger import ledger
from khufu.application import creation_job as creation
from khufu.application import lifecycle, readiness
from khufu.application.jobs import recover
from khufu.domain import jobs
from khufu.domain import ledger as m
from tests.submission_fixture import snapshot
from tests.test_bootstrap import _SAMPLE
from tests.test_creation_readiness import _complete, _start

if typ.TYPE_CHECKING:
    from multiprocessing.process import BaseProcess
    from pathlib import Path


def _run(child: BaseProcess, timeout: float) -> None:
    """Reap the test-owned writer before returning or reporting timeout.

    Raises
    ------
    TimeoutError
        If the writer misses its selected barrier.
    """
    child.start()
    try:
        child.join(timeout)
        if child.is_alive():
            msg = "writer timeout"
            raise TimeoutError(msg)
    finally:
        if child.is_alive():
            child.kill()
            child.join(5)
            assert not child.is_alive(), "Failed to reap writer"


def test_reap_timeout() -> None:
    """An unresponsive writer is killed and joined before timeout propagates."""
    sleeper = multiprocessing.get_context("spawn").Process(
        target=time.sleep, args=(60,)
    )
    with closing(sleeper):
        with pytest.raises(TimeoutError, match="writer timeout"):
            _run(sleeper, 0.1)
        assert sleeper.exitcode == -signal.SIGKILL, "Writer survived test timeout"


def _crash(root: Path, work: creation.Work, boundary: str) -> None:
    """Exit only after SQLite has accepted the selected write prefix."""

    def reached(point: str) -> None:
        """Publish a test-owned barrier outside the transaction."""
        if point == boundary:
            (root / "barrier").write_text(point)
            os._exit(73)

    class Interrupted(adapter._Store):
        """Delegate each real write before injecting abrupt process loss."""

        def insert(self, record: m.Record) -> None:
            """Distinguish inventory from the outcome event."""
            super().insert(record)
            reached(type(record).__name__)

        def save_readiness(self, job: m.Job, body: bytes) -> None:
            """Confirm the immutable record has been written."""
            super().save_readiness(job, body)
            reached("identity")

        def record(
            self, job: m.Digest, change: jobs.Change, event: m.Digest | None
        ) -> None:
            """Stop after the observed effect or the terminal transition."""
            super().record(job, change, event)
            reached(type(change).__name__)

    with mock.patch.object(adapter, "_Store", Interrupted):
        _complete(root, work)
        reached("commit")


@pytest.mark.parametrize(
    "point", ["Inventory", "identity", "Event", "Observation", "State", "commit"]
)
def test_crash(tmp_path: Path, point: str) -> None:
    """A fresh connection observes either open intent or complete readiness."""
    with ledger(tmp_path) as store:
        work = _start(store)
    before = snapshot(tmp_path)
    process = multiprocessing.get_context("spawn").Process(
        target=_crash, args=(tmp_path, work, point)
    )
    with closing(process):
        _run(process, 20)
        assert process.exitcode == 73, "Writer did not reach crash"
    assert (tmp_path / "barrier").read_text() == point, "Wrong crash point"
    job = work.owner.attempt.job
    with ledger(tmp_path) as reader:
        run = recover(reader, job)
        if point != "commit":
            assert snapshot(tmp_path) == before, "Partial result visible"
            assert lifecycle.unresolved(run), "Lost intent"
            return
        assert run.state is jobs.State.SUCCEEDED, "Lost completion"
        assert readiness.read(reader, job).marker == _SAMPLE.client.marker, (
            "Stale marker"
        )
        assert len(reader.events(job)) == 2, "Missing effect event"
        assert reader.worker(job) == work.owner, "Premature finalizer"
