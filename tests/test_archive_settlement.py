"""Recheck archive readers, worker observations and publishing authority."""

import asyncio
import dataclasses as dc
import os
from pathlib import Path
from unittest import mock

import pytest

from khufu.adapters.commands import image_transfer
from khufu.adapters.image_archive import Archive, Cleanup
from khufu.adapters.ledger import ledger
from khufu.application import archive_cleanup as cleanup
from khufu.application.job_controls import Observers
from khufu.application.jobs import advance, recover
from khufu.domain import image_export, jobs
from khufu.domain.image_export import ImageMismatchError
from khufu.domain.image_nodes import Node
from khufu.domain.ledger import LedgerError
from khufu.domain.supervision import Stop
from tests import test_archive_recovery as recovery
from tests.image_fixture import OWNER
from tests.job_fixture import JOB, STEP
from tests.service_fixture import ABSENT_SERVICE
from tests.test_archive_recovery import prepared as prepared

_NODE = Node("demo-worker", "a" * 64, "linux/amd64")


def _measured(archive: Archive) -> image_export.Export:
    """Write a real archive for the reader under test.

    Returns
    -------
    image_export.Export
        The measured export of this reservation.
    """
    recovery._export_fixture(archive)
    export = archive._export
    assert export, "Missing measured export"
    return export


def test_interrupted_reader(tmp_path: Path, prepared: Archive) -> None:
    """A cancelled import cannot retry or acknowledge cleanup on close."""
    directory = tmp_path / "db"
    worker = recovery._worker(directory)
    with ledger(directory) as store, recovery.supervised(store, worker, STEP, prepared):
        reader = _cancel_reader(prepared, _measured(prepared))
        asyncio.run(asyncio.wait_for(reader, 5))
    _assert_unconfirmed(directory, prepared)


def _assert_unconfirmed(directory: Path, archive: Archive) -> None:
    """Check both the transfer result and the independently reopened attempt."""
    assert archive.cleanup is Cleanup.RETAINED, "False absence"
    with ledger(directory) as reopened:
        pending = recover(reopened, JOB).attempts[-1]
        assert pending.intent.effect is jobs.Effect.CLEANUP, "Wrong effect"
        assert not pending.outcome, "Cleanup confirmed without proof"


async def _cancel_reader(archive: Archive, export: image_export.Export) -> None:
    """Cancel only after the external reader has opened its own descriptor."""
    opened = asyncio.Event()

    async def hold(_plan: object, path: Path, *_args: object) -> None:
        """Keep the original inode open until the test cancels the waiter."""
        assert not opened.is_set(), "Repeated unresolved import"
        with path.open("rb") as stream:
            assert stream.read(1), "Empty import"
            opened.set()
            await asyncio.Event().wait()

    with mock.patch.object(image_transfer, "load", side_effect=hold) as launch:
        task = asyncio.create_task(archive.load(export, "demo", _NODE))
        await opened.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        with pytest.raises(ImageMismatchError, match="Unresolved archive reader"):
            await archive.load(export, "demo", _NODE)
        launch.assert_awaited_once()


@pytest.mark.parametrize("change", ["name", "permissions", "descriptor", "after"])
def test_changed_reader(tmp_path: Path, prepared: Archive, change: str) -> None:
    """A dispatch result cannot certify a reader whose path changed."""
    with prepared.reserve(), mock.patch.object(image_transfer, "load") as launch:
        export = _measured(prepared)
        path = prepared._descriptor_path()
        match change:
            case "name":
                prepared.frozen.archive.write_bytes(b"foreign")
            case "permissions":
                path.chmod(0o644)
            case "descriptor":
                with (
                    mock.patch.object(Path, "stat", return_value=tmp_path.stat()),
                    pytest.raises(ImageMismatchError, match="Unverified descriptor"),
                ):
                    prepared._descriptor_path()
                launch.assert_not_awaited()
                return
            case _:
                alias = Path("/dev/fd") / path.name
                assert alias.samefile(path), "Wrong test descriptor"
                with (
                    mock.patch.object(
                        Archive, "_descriptor_path", side_effect=[path, alias]
                    ),
                    pytest.raises(ImageMismatchError, match="Descriptor changed"),
                ):
                    asyncio.run(prepared.load(export, "demo", _NODE))
                launch.assert_awaited_once()
                return
        with pytest.raises(ImageMismatchError, match="Archive"):
            asyncio.run(prepared.load(export, "demo", _NODE))
        launch.assert_not_awaited()


@pytest.mark.parametrize("failure", ["publisher", "commit"])
def test_failed_ack(tmp_path: Path, prepared: Archive, failure: str) -> None:
    """Retain the cancellation and durable intent when final settlement fails."""
    resolve = Archive.resolve
    directory = tmp_path / "db"
    ack = mock.Mock(side_effect=LedgerError)
    if failure == "publisher":
        patch = mock.patch.object(
            Archive, "resolve", lambda a, j, uid, i: resolve(a, dc.replace(j), uid, i)
        )
    else:
        patch = mock.patch.object(cleanup.ArchiveJournal, "complete", ack)
    with (
        ledger(directory) as store,
        patch,
        pytest.raises(asyncio.CancelledError),
        recovery.supervised(store, recovery._worker(directory), STEP, prepared),
        mock.MagicMock(__exit__=mock.Mock(side_effect=asyncio.CancelledError)),
    ):
        assert prepared.cleanup is Cleanup.PENDING, "Unreserved attempt"
    if failure == "commit":
        ack.assert_called_once()
    _assert_unconfirmed(directory, prepared)


@pytest.mark.parametrize("change", ["stop", "terminal"])
def test_changed_owner(tmp_path: Path, prepared: Archive, change: str) -> None:
    """An intervening stop or terminal transition invalidates loss evidence."""
    directory = tmp_path / "db"
    recovery._crash(directory, prepared, "write")
    stopped = dc.replace(OWNER, stop=Stop("signal", "TERM"))

    def change_job(_attempt: object) -> object:
        """Commit a change before acquiring the recovery lock.

        Returns
        -------
        object
            The previous observation of absence.
        """
        with ledger(directory) as writer:
            if change == "stop":
                with writer.transaction():
                    writer.save_worker(stopped)
                return ABSENT_SERVICE
            states = jobs.State
            for state in (states.INTERRUPTED, states.RECONCILING, states.INDETERMINATE):
                advance(writer, JOB, state)

        return ABSENT_SERVICE

    inspect = mock.Mock(side_effect=change_job)
    lost = cleanup.LostWorker(recovery._worker(directory), Observers(inspect=inspect))
    with ledger(directory) as store, mock.patch.object(Archive, "resolve") as resolve:
        assert not cleanup.recover_cleanup(store, lost, STEP, prepared), (
            "Stale recovery"
        )
        inspect.assert_called_once_with(OWNER.attempt)
        resolve.assert_not_called()
        if change == "stop":
            assert store.worker(JOB) == stopped, "Concurrent stop lost"
        else:
            assert recover(store, JOB).state is jobs.State.INDETERMINATE, "Replay"


@pytest.mark.parametrize("failure", [None, TimeoutError, asyncio.CancelledError])
def test_unconfirmed_close(
    tmp_path: Path, prepared: Archive, failure: type[BaseException] | None
) -> None:
    """A late close error cannot settle the publisher or replace cancellation."""
    directory = tmp_path / "db"
    worker = recovery._worker(directory)
    close = os.close
    original = failure() if failure else None
    attempted = []

    def fail_archive(fd: int) -> None:
        """Simulate an error reported after the descriptor number was released.

        Raises
        ------
        OSError
            Closing the exact archive returned an error.
        """
        close(fd)
        if fd == archive_fd:
            attempted.append(fd)
            msg = "Unconfirmed close"
            raise OSError(msg)

    primary = failure or OSError
    unwind = mock.Mock(side_effect=original, return_value=False)
    archive_fd = -1
    with (
        ledger(directory) as store,
        mock.patch.object(cleanup.ArchiveJournal, "complete") as complete,
        pytest.raises(primary) as raised,
        mock.patch.object(os, "close", fail_archive),
        recovery.supervised(store, worker, STEP, prepared),
        mock.MagicMock(__exit__=unwind),
    ):
        archive_fd = prepared._owned().fileno()
    if original is not None:
        assert raised.value is original, "Replaced primary error"
    else:
        assert str(raised.value) == "Unconfirmed close", "Changed close error"
    assert attempted == [archive_fd], "Missing or retried close"
    complete.assert_not_called()
    _assert_unconfirmed(directory, prepared)
    with ledger(directory) as reopened:
        lost = cleanup.LostWorker(worker, recovery._GONE)
        assert not cleanup.recover_cleanup(reopened, lost, STEP, prepared), (
            "False replay"
        )
