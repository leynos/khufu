"""Keep settlement pending when a writer outlives its publisher."""

import asyncio
import errno
import os
import typing as typ
from unittest import mock

import cuprum
import pytest

from khufu.adapters.commands import image_transfer
from khufu.adapters.image_archive import Cleanup
from khufu.adapters.ledger import ledger
from khufu.application.archive_cleanup import (
    ArchiveJournal,
    LostWorker,
    managed,
    recover_cleanup,
)
from khufu.application.jobs import recover
from khufu.domain.image_export import ImageMismatchError
from tests import job_fixture as graph
from tests import test_archive_recovery as recovery
from tests import test_archive_settlement as settlement
from tests.test_archive_recovery import prepared as prepared

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.adapters.image_archive import Archive


@pytest.mark.parametrize("finish", ["return", "cancel"])
def test_detached_writer(tmp_path: Path, prepared: Archive, finish: str) -> None:
    """A later writer exit cannot recreate publisher authority."""
    directory = tmp_path / "db"
    worker = recovery._worker(directory)

    async def exercise() -> None:
        """Observe the duplicate before letting the command return."""
        entered = asyncio.Event()
        release = asyncio.Event()
        descriptors = []

        async def pause(
            *, context: cuprum.ExecutionContext, **_options: object
        ) -> mock.Mock:
            """Hold the real binary sink until after publication ends.

            Returns
            -------
            mock.Mock
                A controlled success status.
            """
            sink = context.stdout_sink
            assert sink, "Missing export sink"
            descriptors.append(sink.fileno())
            entered.set()
            await release.wait()
            return mock.Mock(exit_code=0)

        with (
            mock.patch.object(image_transfer, "inspect"),
            mock.patch.object(cuprum.SafeCmd, "run", side_effect=pause),
            mock.patch.object(
                ArchiveJournal,
                "complete",
                autospec=True,
                side_effect=ArchiveJournal.complete,
            ) as complete,
        ):
            with (
                ledger(directory) as store,
                managed(store, worker, graph.STEP, prepared),
            ):
                original = os.fstat(prepared._owned().fileno())
                task = asyncio.create_task(prepared.export())
                await entered.wait()
            try:
                (duplicate,) = descriptors
                assert os.path.samestat(original, os.fstat(duplicate)), "Lost duplicate"
                complete.assert_not_called()
                settlement._assert_unconfirmed(directory, prepared)
            finally:
                if finish == "cancel":
                    task.cancel()
                release.set()
                results = await asyncio.gather(task, return_exceptions=True)
            expected = asyncio.CancelledError if finish == "cancel" else ValueError
            assert isinstance(results[0], expected), "Export survived scope exit"
            with pytest.raises(OSError, check=lambda error: error.errno == errno.EBADF):
                os.fstat(duplicate)
            complete.assert_not_called()

    asyncio.run(asyncio.wait_for(exercise(), 10))
    settlement._assert_unconfirmed(directory, prepared)
    with ledger(directory) as reopened:
        lost = LostWorker(worker, recovery._GONE)
        assert not recover_cleanup(reopened, lost, graph.STEP, prepared), "False replay"


class _Descriptor:
    """Observe only the transfer adapter's duplicate and release attempts."""

    devnull = os.devnull

    def __init__(self, fault: str) -> None:
        """Select when the owned close fails."""
        self.fault = fault
        self.fd: int | None = None
        self.attempts: list[int] = []
        self.failure = OSError("Unconfirmed duplicate close")

    def dup(self, fd: int) -> int:
        """Capture the real duplicate.

        Returns
        -------
        int
            An independently owned descriptor.
        """
        assert self.fd is None, "Duplicate acquired twice"
        self.fd = os.dup(fd)
        return self.fd

    def close(self, fd: int) -> None:
        """Simulate an error before or after kernel release."""
        assert fd == self.fd, "Wrong descriptor"
        self.attempts.append(fd)
        if self.fault == "before":
            raise self.failure
        self.cleanup()
        if self.fault == "after":
            raise self.failure

    def cleanup(self) -> None:
        """Release only a test-owned duplicate whose close was intercepted."""
        if self.fd is not None:
            owned, self.fd = self.fd, None
            os.close(owned)


def _exercise_release(
    archive: Archive, control: _Descriptor, failure: BaseException | None
) -> None:
    """Check that the primary failure survives any late close failure."""
    constructor = ValueError("Constructor failed")
    broken = control.fault == "constructor"
    writer = mock.Mock(side_effect=constructor) if broken else image_transfer._Writer
    expected = constructor if broken else failure
    if expected is None and control.fault != "normal":
        expected = control.failure
    error = type(expected) if expected is not None else ImageMismatchError
    run = mock.AsyncMock(side_effect=failure, return_value=mock.Mock(exit_code=1))
    with (
        mock.patch.object(image_transfer, "inspect"),
        mock.patch.object(image_transfer, "_Writer", writer),
        mock.patch.object(image_transfer, "os", control),
        mock.patch.object(cuprum.SafeCmd, "run", run),
        pytest.raises(error) as raised,
    ):
        asyncio.run(archive.export())
    if expected is not None:
        assert raised.value is expected, "Lost primary error"
    assert run.await_count == int(not broken), "Unexpected launch"
    assert len(control.attempts) == 1, "Missing or repeated close"


@pytest.mark.parametrize("fault", ["constructor", "before", "after", "normal"])
@pytest.mark.parametrize("primary", [None, asyncio.CancelledError, TimeoutError])
def test_writer_release(
    tmp_path: Path, prepared: Archive, fault: str, primary: type[BaseException] | None
) -> None:
    """Only explicit duplicate closure can permit completion."""
    directory = tmp_path / "db"
    control = _Descriptor(fault)
    try:
        with ledger(directory) as store:
            with managed(store, recovery._worker(directory), graph.STEP, prepared):
                _exercise_release(prepared, control, primary() if primary else None)
            outcome = recover(store, graph.JOB).attempts[-1].outcome
            confirmed = fault in {"normal", "constructor"}
            assert (outcome is not None) == confirmed, "Wrong release receipt"
            assert (prepared.cleanup is Cleanup.ABSENT) == confirmed, "False absence"
    finally:
        control.cleanup()


def test_inspection_outlives_scope(tmp_path: Path, prepared: Archive) -> None:
    """An active writer blocks settlement even before it acquires a duplicate."""
    directory = tmp_path / "db"
    worker = recovery._worker(directory)

    async def exercise() -> None:
        """End publication after inspection starts and before save."""
        entered = asyncio.Event()

        async def hold(*_args: object) -> None:
            """Wait until the test cancels this detached export."""
            entered.set()
            await asyncio.Event().wait()

        with (
            ledger(directory) as store,
            mock.patch.object(image_transfer, "inspect", side_effect=hold),
            mock.patch.object(image_transfer, "save") as save,
        ):
            with managed(store, worker, graph.STEP, prepared):
                task = asyncio.create_task(prepared.export())
                await entered.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            save.assert_not_called()

    asyncio.run(asyncio.wait_for(exercise(), 10))
    settlement._assert_unconfirmed(directory, prepared)


def test_sink_close_error(prepared: Archive) -> None:
    """A diagnostic sink close error must preserve an earlier command failure."""
    cancelled = asyncio.CancelledError()
    discard = mock.MagicMock()
    discard.__exit__.configure_mock(side_effect=OSError)
    with (
        prepared.reserve(),
        mock.patch.object(image_transfer, "inspect"),
        mock.patch.object(image_transfer, "_discard", return_value=discard),
        mock.patch.object(cuprum.SafeCmd, "run", side_effect=cancelled),
        pytest.raises(asyncio.CancelledError) as raised,
    ):
        asyncio.run(asyncio.wait_for(prepared.export(), 5))
    assert raised.value is cancelled, "Replaced cancellation"
    discard.__exit__.assert_called_once()
