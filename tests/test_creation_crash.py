"""Bounded subprocess checks for interrupted creation writers."""

import asyncio
import os
import signal
import sys
import time
from pathlib import Path
from unittest import mock

import pytest

from khufu.adapters import ledger as adapter
from khufu.adapters.ledger import ledger
from khufu.application import creation_job as creation
from khufu.application import lifecycle, readiness
from khufu.application.jobs import recover
from khufu.domain import bootstrap, jobs
from khufu.domain import ledger as m
from tests.submission_fixture import snapshot
from tests.test_bootstrap import _SAMPLE
from tests.test_creation_readiness import _complete, _start


async def _run(root: Path, point: str) -> int:
    """Start a fresh interpreter outside the coverage worker's import hooks.

    Returns
    -------
    int
        Exit code after reaping the test-owned writer.

    Raises
    ------
    TimeoutError
        If the writer misses its selected barrier.
    """
    child = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "tests.test_creation_crash", str(root), point
    )
    try:
        async with asyncio.timeout(0.1 if point == "sleep" else 20):
            return await child.wait()
    except TimeoutError:
        message = "writer timeout"
        raise TimeoutError(message) from None
    finally:
        if child.returncode is None:
            child.kill()
            status = await asyncio.wait_for(child.wait(), 5)
            assert status == -signal.SIGKILL, "Writer survived test timeout"


def test_reap_timeout(tmp_path: Path) -> None:
    """An unresponsive writer is killed and joined before timeout propagates."""
    with pytest.raises(TimeoutError, match="writer timeout"):
        asyncio.run(_run(tmp_path, "sleep"))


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

        def save_readiness(self, job: m.Job, target: bootstrap.Identity) -> None:
            """Confirm the immutable record has been written."""
            super().save_readiness(job, target)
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
    assert asyncio.run(_run(tmp_path, point)) == 73, "Writer missed crash"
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


if __name__ == "__main__":
    directory, boundary = sys.argv[1:]
    if boundary == "sleep":
        time.sleep(60)
    else:
        root = Path(directory)
        with ledger(root) as store:
            (job,) = store.job_ids()
            owner = store.worker(job)
            assert owner is not None, "Missing worker"
            work = creation.reconstruct(store, owner)
        _crash(root, work, boundary)
