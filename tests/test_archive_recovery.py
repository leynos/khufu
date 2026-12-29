"""Reopen the actual ledger after worker death at archive publication boundaries."""

import asyncio
import dataclasses as dc
import os
import sys
import typing as typ
from pathlib import Path
from unittest import mock

import pytest

from khufu.adapters import frozen
from khufu.adapters.commands import image_transfer
from khufu.adapters.image_archive import Archive
from khufu.adapters.image_declaration import local_tag
from khufu.adapters.ledger import ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application.archive_cleanup import (
    ArchiveJournal,
    LostWorker,
    recover_cleanup,
)
from khufu.application.archive_cleanup import managed as supervised
from khufu.application.images import ImageWorker
from khufu.application.job_controls import Observers
from khufu.application.jobs import recover
from khufu.domain import jobs
from khufu.domain.image_receipts import ImageReceipt, Phase
from khufu.domain.images import ImagePlan
from khufu.domain.ledger import Digest
from khufu.domain.supervision import Observation
from tests import job_fixture as graph
from tests.image_archive_fixture import image_tar
from tests.image_fixture import OWNER, run_build, start_worker
from tests.protocol_wheel import capture

_GONE = Observers(inspect=lambda _: Observation("not-found", "inactive", "", ""))


@pytest.fixture
def prepared(tmp_path: Path) -> Archive:
    """Build a real committed image receipt with a controlled Podman response.

    Returns
    -------
    Archive
        An unused archive belonging to the claimed job.
    """
    src = tmp_path / "source"
    src.mkdir()
    (src / "Dockerfile").write_bytes(b"FROM scratch")
    context = frozen.freeze(src, tmp_path, frozen.Inputs("linux/amd64", "Dockerfile"))
    _, identity = image_tar(context.plan.name)
    directory = tmp_path / "db"
    with ledger(directory) as store:
        start_worker(store)
        with mock.patch.object(frozen.Frozen, "build", return_value=identity):
            run_build(store, directory, context)
    build = dc.replace(
        ImageReceipt.reserve(context.plan), phase=Phase.SUCCEEDED, identity=identity
    )
    return Archive(graph.JOB, context, build)


def _worker(directory: Path) -> ImageWorker:
    """Use a fresh lock descriptor after restart.

    Returns
    -------
    ImageWorker
        The original invocation, never an invented successor.
    """
    return ImageWorker(OWNER, EnvironmentLocks(directory), timeout=0)


def _die(*_args: object, **_kwargs: object) -> typ.Never:
    """Simulate abrupt termination without context cleanup."""
    os._exit(os.EX_TEMPFAIL)


def _transfer(directory: Path, archive: Archive, boundary: str) -> None:
    """Reach a designated crash point in a separate interpreter."""
    with ledger(directory) as store:
        managed = supervised(store, _worker(directory), graph.STEP, archive)
        if boundary in {"reserve", "link"}:
            target = ArchiveJournal if boundary == "reserve" else os
            with mock.patch.object(target, boundary, _die), managed:
                pytest.fail("missed publication boundary")
        with mock.patch.object(ArchiveJournal, "complete", _die), managed:
            if boundary == "export":
                data, _ = image_tar(archive.build.name)
                archive.frozen.archive.write_bytes(data)
                with (
                    mock.patch.object(image_transfer, "inspect"),
                    mock.patch.object(image_transfer, "save"),
                ):
                    asyncio.run(archive.export())
                _die()
            archive.frozen.archive.write_bytes(b"partial")
            if boundary == "write":
                _die()


def _restart(directory: Path, nonce: str, boundary: str) -> None:
    """Reconstruct the controlled build from its ledger in a fresh interpreter."""
    with ledger(directory) as store:
        attempt = Digest.of(local_tag(nonce).encode())
        receipt = store.image_receipt(graph.JOB, graph.STEP, attempt)
    assert receipt is not None, "Missing image receipt"
    assert receipt.nonce == nonce, "Wrong image receipt"
    plan = ImagePlan(
        receipt.fingerprint,
        nonce,
        frozen.Inputs(receipt.platform, receipt.recipe),
        receipt.name,
        receipt.arguments,
    )
    root = directory.parent
    context = frozen.Frozen(root / "source", root / nonce / plan.fingerprint, plan)
    context.verify()
    _transfer(directory, Archive(graph.JOB, context, receipt), boundary)


def _crash(directory: Path, archive: Archive, boundary: str) -> None:
    """Require the child to reach the intended boundary."""
    # A fresh exec avoids the frozen runpy import in multiprocessing.spawn
    # inside SlipCover's instrumented pytest worker.
    child = capture(
        sys.executable,
        "-m",
        "tests.test_archive_recovery",
        directory,
        archive.build.nonce,
        boundary,
    )
    status, _, _ = asyncio.run(asyncio.wait_for(child, timeout=20))
    assert status == os.EX_TEMPFAIL, "Missed process loss boundary"


@pytest.mark.parametrize("boundary", ["reserve", "link", "write", "export", "complete"])
def test_worker_death(tmp_path: Path, prepared: Archive, boundary: str) -> None:
    """Repeated recovery closes only committed intent after verified loss."""
    directory = tmp_path / "db"
    path = prepared.frozen.archive
    _crash(directory, prepared, boundary)
    assert path.exists() == (boundary in {"write", "export"}), (
        "Unexpected publication state"
    )
    expected = boundary != "reserve"
    for _ in range(2):
        with ledger(directory) as store:
            status = recover_cleanup(
                store, LostWorker(_worker(directory), _GONE), graph.STEP, prepared
            )
            assert status is expected, "Wrong cleanup status"
            history = recover(store, graph.JOB)
            assert len(history.attempts) == 1 + (boundary != "reserve"), "Replay"
            assert history.attempts[-1].outcome, "Missing outcome"
            assert not path.exists(), "Leaked archive"
            if boundary == "export":
                event = jobs.effect_event(graph.JOB, history.attempts[-1].intent)
                assert len(store.artefacts(event.event)) == 1, "Missing export evidence"


@pytest.mark.parametrize("replacement", ["marker", "symlink", "inode", "live"])
def test_conflict(tmp_path: Path, prepared: Archive, replacement: str) -> None:
    """Ownership requires more than the path, inode or existence of an intent."""
    directory = tmp_path / "db"
    path = prepared.frozen.archive
    _crash(directory, prepared, "write")
    match replacement:
        case "marker":
            os.setxattr(path, "user.khufu.archive", b"changed")
        case "symlink":
            path.unlink()
            path.symlink_to(tmp_path / "foreign")
        case "inode":
            path.unlink()
            path.write_bytes(b"foreign")
    checks = Observers() if replacement == "live" else _GONE
    with ledger(directory) as store:
        status = recover_cleanup(
            store, LostWorker(_worker(directory), checks), graph.STEP, prepared
        )
        assert not status, "Conflict ignored"
        assert not recover(store, graph.JOB).attempts[-1].outcome, "False completion"
        assert path.is_symlink() or path.exists(), "Foreign entry removed"


def test_interrupted(tmp_path: Path, prepared: Archive) -> None:
    """A pending archive must survive ordinary reconciliation for targeted cleanup."""
    from khufu.application.jobs import advance
    from khufu.application.lifecycle import resume
    from khufu.domain.ledger import Job

    directory = tmp_path / "db"
    _crash(directory, prepared, "write")
    with ledger(directory) as store:
        advance(store, graph.JOB, jobs.State.INTERRUPTED)
        job = store.lookup(Job, graph.JOB)
        assert job is not None, "Missing job"
        state = resume(store, job, observers=_GONE)
        assert state is jobs.State.RECONCILING, "Lost cleanup opportunity"
        lost = LostWorker(_worker(directory), _GONE)
        assert recover_cleanup(store, lost, graph.STEP, prepared), "Retained archive"
        assert not prepared.frozen.archive.exists(), "Leaked partial export"


def test_primary_failure(tmp_path: Path, prepared: Archive) -> None:
    """A refused removal records independent evidence without hiding cancellation.

    Raises
    ------
    asyncio.CancelledError
        Injected in the transfer window and asserted by the test.
    """
    directory = tmp_path / "db"
    with ledger(directory) as store:
        with (
            pytest.raises(asyncio.CancelledError),
            mock.patch.object(os, "unlink", side_effect=PermissionError),
            supervised(store, _worker(directory), graph.STEP, prepared),
        ):
            raise asyncio.CancelledError
        pending = recover(store, graph.JOB).attempts[-1]
        event = jobs.effect_event(graph.JOB, pending.intent)
        assert not pending.outcome, "Cleanup failed but was recorded as complete"
        assert store.artefacts(event.event), "Missing independent conflict receipt"
        lost = LostWorker(_worker(directory), _GONE)
        assert recover_cleanup(store, lost, graph.STEP, prepared), "Failed retry"


def test_stale_worker(tmp_path: Path, prepared: Archive) -> None:
    """A mismatched invocation never removes a previously owned path."""
    directory = tmp_path / "db"
    _crash(directory, prepared, "write")
    stale = dc.replace(_worker(directory), owner=dc.replace(OWNER, invocation="b" * 32))
    with ledger(directory) as store, pytest.raises(jobs.TransitionError):
        recover_cleanup(store, LostWorker(stale, _GONE), graph.STEP, prepared)
    assert prepared.frozen.archive.exists(), "Stale worker removed the file"


def test_foreign_invocation(tmp_path: Path, prepared: Archive) -> None:
    """The concrete adapter must refuse even an exact file under a foreign claim."""
    directory = tmp_path / "db"
    with ledger(directory) as store:
        journal = ArchiveJournal(store, OWNER, graph.STEP, prepared.build)
        assert OWNER.invocation, "Missing worker claim"
        with Archive.publish(prepared, journal, OWNER.invocation):
            intent = recover(store, graph.JOB).attempts[-1].intent
            assert not Archive.resolve(prepared, journal, "other", intent), (
                "Foreign worker acknowledged cleanup"
            )
            assert prepared.frozen.archive.exists(), "Foreign worker removed archive"
            assert not recover(store, graph.JOB).attempts[-1].outcome, "Lost intent"
        assert not prepared.frozen.archive.exists(), "Owner did not remove archive"
        assert recover(store, graph.JOB).attempts[-1].outcome, "Missing outcome"


if __name__ == "__main__":
    _restart(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
