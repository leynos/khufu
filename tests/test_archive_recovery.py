"""Reopen the actual ledger after worker death at archive publication boundaries."""

import asyncio
import contextlib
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

if typ.TYPE_CHECKING:
    from khufu.ports.ledger import LedgerReader

from tests import job_fixture as graph
from tests.image_archive_fixture import image_tar
from tests.image_fixture import OWNER, run_build, start_worker
from tests.protocol_wheel import capture
from tests.service_fixture import ABSENT_SERVICE

_GONE = Observers(inspect=lambda _: ABSENT_SERVICE)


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
    with ledger(directory) as store, contextlib.ExitStack() as stack:
        if boundary in {"reserve", "complete"}:
            stack.enter_context(mock.patch.object(ArchiveJournal, boundary, _die))
        stack.enter_context(supervised(store, _worker(directory), graph.STEP, archive))
        if boundary == "opened":
            _die()
        if boundary in {"write", "complete"}:
            os.write(archive._owned().fileno(), b"partial")
        else:
            _export_fixture(archive)
        if boundary in {"export", "write"}:
            _die()


def _export_fixture(archive: Archive) -> None:
    """Supply real OCI bytes while intercepting the two engine commands."""
    data, _ = image_tar(archive.build.name)
    os.write(archive._owned().fileno(), data)
    with (
        mock.patch.object(image_transfer, "inspect"),
        mock.patch.object(image_transfer, "save"),
    ):
        asyncio.run(archive.export())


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
    # A fresh exec avoids the frozen runpy import under SlipCover.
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


@pytest.mark.parametrize(
    "boundary", ["reserve", "opened", "write", "export", "complete"]
)
def test_worker_death(tmp_path: Path, prepared: Archive, boundary: str) -> None:
    """Repeated recovery cannot infer closure from worker loss."""
    directory = tmp_path / "db"
    path = prepared.frozen.archive
    _crash(directory, prepared, boundary)
    assert not path.exists(), "Unexpected publication state"
    lost = LostWorker(_worker(directory), _GONE)
    for _ in range(2):
        with ledger(directory) as store:
            status = recover_cleanup(store, lost, graph.STEP, prepared)
            assert not status, "False acknowledgement"
            history = recover(store, graph.JOB)
            assert len(history.attempts) == 1 + (boundary != "reserve"), "Replay"
            assert bool(history.attempts[-1].outcome) == (boundary == "reserve"), (
                "Outcome"
            )
            assert not path.exists(), "Leaked archive"
            if boundary == "export":
                data, _ = image_tar(prepared.build.name)
                _assert_receipt(store, history.attempts[-1], data)


@pytest.mark.parametrize("replacement", ["marker", "symlink", "inode", "live"])
def test_conflict(tmp_path: Path, prepared: Archive, replacement: str) -> None:
    """Ownership requires more than the path, inode or existence of an intent."""
    directory = tmp_path / "db"
    path = prepared.frozen.archive
    _crash(directory, prepared, "write")
    match replacement:
        case "marker":
            path.write_bytes(b"foreign")
            os.setxattr(path, "user.khufu.archive", b"changed")
        case "symlink":
            path.symlink_to(tmp_path / "foreign")
        case "inode":
            path.write_bytes(b"foreign")
    checks = Observers() if replacement == "live" else _GONE
    with ledger(directory) as store:
        status = recover_cleanup(
            store, LostWorker(_worker(directory), checks), graph.STEP, prepared
        )
        assert not status, "Conflict ignored"
        assert not recover(store, graph.JOB).attempts[-1].outcome, "False completion"
        if replacement == "live":
            assert not path.exists(), "Published file"
        else:
            assert path.is_symlink() or path.exists(), "Foreign entry removed"


@pytest.mark.parametrize("resume_first", [False, True])
def test_interrupted(tmp_path: Path, prepared: Archive, *, resume_first: bool) -> None:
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
        if resume_first:
            state = resume(store, job, observers=_GONE)
            assert state is jobs.State.RECONCILING, "Lost cleanup opportunity"
        lost = LostWorker(_worker(directory), _GONE)
        assert not recover_cleanup(store, lost, graph.STEP, prepared), "False close"
        assert recover(store, graph.JOB).state is jobs.State.RECONCILING, "Replay"
        assert not prepared.frozen.archive.exists(), "Leaked partial export"


def test_primary_failure(tmp_path: Path, prepared: Archive) -> None:
    """Record independent evidence without hiding cancellation."""
    directory = tmp_path / "db"
    with ledger(directory) as store:
        with (
            pytest.raises(asyncio.CancelledError),
            supervised(store, _worker(directory), graph.STEP, prepared),
            mock.MagicMock(__exit__=mock.Mock(side_effect=asyncio.CancelledError)),
        ):
            prepared.frozen.archive.write_bytes(b"other")
        pending = recover(store, graph.JOB).attempts[-1]
        event = jobs.effect_event(graph.JOB, pending.intent)
        assert not pending.outcome, "Cleanup failed but was recorded as complete"
        assert store.artefacts(event.event), "Missing independent conflict receipt"
        lost = LostWorker(_worker(directory), _GONE)
        prepared.frozen.archive.unlink()
        assert not recover_cleanup(store, lost, graph.STEP, prepared), "False retry"


def test_stale_worker(tmp_path: Path, prepared: Archive) -> None:
    """A mismatched invocation never removes a previously owned path."""
    directory = tmp_path / "db"
    _crash(directory, prepared, "write")
    prepared.frozen.archive.write_bytes(b"other")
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
            for claimant in ("other", OWNER.invocation):
                assert not prepared.resolve(journal, claimant, intent), "Early close"
            assert os.fstat(prepared._owned().fileno()).st_nlink == 0, "Lost inode"
            assert not recover(store, graph.JOB).attempts[-1].outcome, "Lost intent"
        assert not prepared.frozen.archive.exists(), "Owner did not remove archive"
        assert recover(store, graph.JOB).attempts[-1].outcome, "Missing outcome"


def test_worker_return(tmp_path: Path, prepared: Archive) -> None:
    """Normal return commits the measured digest before cleanup completion."""
    directory = tmp_path / "db"
    _restart(directory, prepared.build.nonce, "return")
    assert not prepared.frozen.archive.exists(), "Leaked successful export"
    with ledger(directory) as store:
        history = recover(store, graph.JOB)
        assert len(history.attempts) == 2, "Unexpected dispatch"
        cleanup = history.attempts[-1]
        lost = LostWorker(_worker(directory), _GONE)
        assert recover_cleanup(store, lost, graph.STEP, prepared), "Lost replay"
        assert recover(store, graph.JOB) == history, "Replay changed history"
        assert cleanup.outcome is not None, "Missing cleanup"
        assert cleanup.outcome.result is jobs.Result.SUCCESS, "Failed cleanup"
        data, _ = image_tar(prepared.build.name)
        _assert_receipt(store, cleanup, data)


def _assert_receipt(store: LedgerReader, attempt: jobs.Attempt, data: bytes) -> None:
    """Bind the sole evidence digest to this exact intent and payload."""
    key = jobs.effect_event(graph.JOB, attempt.intent).event
    expected = Digest.of(key.value + Digest.of(data).value)
    receipts = store.artefacts(key)
    assert len(receipts) == 1, "Missing or duplicate evidence"
    assert receipts[0].digest == expected, "Wrong evidence"


@pytest.mark.parametrize(
    "boundary", ["reserve", "opened", "write", "export", "complete"]
)
def test_worker_unwind(tmp_path: Path, prepared: Archive, boundary: str) -> None:
    """Exception unwinding cleans up earlier than abrupt process death."""
    directory = tmp_path / "db"
    with (
        mock.patch.object(os, "_exit", side_effect=SystemExit) as exit_process,
        pytest.raises(SystemExit),
    ):
        _restart(directory, prepared.build.nonce, boundary)
    exit_process.assert_called_once_with(os.EX_TEMPFAIL)
    assert not prepared.frozen.archive.exists(), "Leaked file during unwind"
    with ledger(directory) as store:
        attempts = recover(store, graph.JOB).attempts
        if boundary == "reserve":
            assert len(attempts) == 1, "Invented a cleanup step"
        else:
            assert len(attempts) == 2, "Missing durable reservation"
            assert bool(attempts[-1].outcome) == (boundary != "complete"), (
                "Unwind concealed an interrupted acknowledgement"
            )


def test_recovery_requires_worker(tmp_path: Path, prepared: Archive) -> None:
    """An empty ledger supplies neither a worker nor cleanup authority."""
    directory = tmp_path / "empty"
    lost = LostWorker(_worker(directory), _GONE)
    with ledger(directory) as store:
        assert not recover_cleanup(store, lost, graph.STEP, prepared), "False cleanup"
        journal = ArchiveJournal(store, OWNER, graph.STEP, prepared.build)
        with pytest.raises(jobs.TransitionError):
            journal.verify()
        foreign = dc.replace(prepared, job=Digest.of(b"other"))
        with pytest.raises(jobs.TransitionError):
            recover_cleanup(store, lost, graph.STEP, foreign)


def test_open_directory_permissions(prepared: Archive) -> None:
    """Check permissions on the actual directory opened after path validation."""
    from khufu.adapters import archive_file
    from khufu.domain.image_export import ImageMismatchError

    prepared.frozen.archive.parent.chmod(0o755)
    with (
        pytest.raises(ImageMismatchError, match="Unsafe archive directory"),
        mock.patch.object(os, "open", wraps=os.open) as opened,
        contextlib.ExitStack() as stack,
    ):
        stack.enter_context(archive_file.directory(prepared.frozen.archive))
    opened.assert_called_once()


def test_recreated_during_cleanup(tmp_path: Path, prepared: Archive) -> None:
    """A recreated file must survive repeated recovery with one conflict record."""
    path = prepared.frozen.archive
    unlink = os.unlink

    def replace(name: str, *, dir_fd: int) -> None:
        """Simulate a foreign writer at the final removal boundary."""
        path.write_bytes(b"foreign")
        unlink(name, dir_fd=dir_fd)

    worker = _worker(tmp_path / "db")
    with ledger(tmp_path / "db") as store:
        with (
            mock.patch.object(os, "unlink", replace),
            supervised(store, worker, graph.STEP, prepared),
        ):
            if not path.exists():
                path.write_bytes(b"foreign")
        lost = LostWorker(worker, _GONE)
        assert not recover_cleanup(store, lost, graph.STEP, prepared), "False recovery"
        assert path.read_bytes() == b"foreign", "Deleted replacement"
        _assert_conflict(store)


def _assert_conflict(store: LedgerReader) -> None:
    """One durable conflict leaves the cleanup intent pending."""
    attempt = recover(store, graph.JOB).attempts[-1]
    assert not attempt.outcome, "Acknowledged a cleanup conflict"
    _assert_receipt(store, attempt, b"archive-conflict")


def test_replaced_parent(tmp_path: Path, prepared: Archive) -> None:
    """A new parent cannot authorize cleanup even before another file appears."""
    directory = tmp_path / "db"
    path = prepared.frozen.archive
    _crash(directory, prepared, "write")
    path.write_bytes(b"foreign")
    original = path.stat()
    displaced = path.parent.rename(tmp_path / "displaced")
    path.parent.mkdir(mode=0o700)
    lost = LostWorker(_worker(directory), _GONE)
    with ledger(directory) as store:
        assert not recover_cleanup(store, lost, graph.STEP, prepared), "No entry"
        (displaced / path.name).rename(path)
        assert not recover_cleanup(store, lost, graph.STEP, prepared), "Removed"
        assert path.stat().st_ino == original.st_ino, "Replaced foreign archive"
        assert path.read_bytes() == b"foreign", "Mutated foreign archive"
        _assert_conflict(store)


if __name__ == "__main__":
    _restart(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
