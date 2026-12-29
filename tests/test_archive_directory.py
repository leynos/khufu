"""Verify every directory release against a committed cleanup intent."""

import asyncio
import errno
import os
import typing as typ
from contextlib import nullcontext
from os import close as kernel_close
from unittest import mock

import pytest

from khufu.adapters import archive_file
from khufu.adapters.archive_file import _close_directory
from khufu.adapters.image_archive import Cleanup
from khufu.adapters.ledger import ledger
from khufu.application import archive_cleanup as cleanup
from khufu.application.jobs import recover
from khufu.domain import jobs
from tests import job_fixture as graph
from tests import test_archive_recovery as recovery
from tests.test_archive_recovery import prepared as prepared

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.adapters.image_archive import Archive
    from khufu.domain.ledger import Digest


# The inner publication closes before the outer anonymous file owner.
_STAGES = ("publish", "owner", "finish", "scope")


def _release_test_fd(fd: int) -> None:
    """Verify closure immediately, before the descriptor can be reused."""
    kernel_close(fd)
    with pytest.raises(OSError, check=lambda error: error.errno == errno.EBADF):
        os.fstat(fd)


class _CloseProbe:
    """Inject exactly one error while retaining ownership of a skipped close."""

    def __init__(self, stage: str, timing: str) -> None:
        """Select one of the four directory lifetimes."""
        self.stage = stage
        self.timing = timing
        self.visited: list[str] = []
        self.failure = OSError("Unconfirmed directory release")
        self.unclosed: int | None = None
        self.calls = 0

    def close(self, fd: int) -> None:
        """Report an error on one side of the kernel operation."""
        self.calls += 1
        assert self.calls == 1, "Repeated close"
        if self.timing == "before":
            self.unclosed = fd
        else:
            _release_test_fd(fd)
        raise self.failure

    def observe(
        self, fd: int, handle: archive_file.Handle | None, primary: BaseException | None
    ) -> None:
        """Interpose on the selected directory only, leaving file release intact."""
        stage = _STAGES[len(self.visited)]
        self.visited.append(stage)
        if stage != self.stage:
            _close_directory(fd, handle, primary)
            return
        with mock.patch.object(os, "close", self.close):
            _close_directory(fd, handle, primary)

    def teardown(self) -> None:
        """Release only a descriptor intercepted before the kernel call."""
        if self.unclosed is not None:
            _release_test_fd(self.unclosed)
            self.unclosed = None


def _exercise(
    directory: Path, archive: Archive, probe: _CloseProbe, primary: BaseException | None
) -> jobs.Intent:
    """Record the identity before the first injected failure.

    Returns
    -------
    jobs.Intent
        The actual committed cleanup reservation.
    """
    reserve = cleanup.ArchiveJournal.reserve
    intents = []

    def capture(
        journal: cleanup.ArchiveJournal, scope: Digest, marker: Digest
    ) -> jobs.Intent:
        """Retain the real receipt even when entering the context fails.

        Returns
        -------
        jobs.Intent
            The journal's own result.
        """
        intent = reserve(journal, scope, marker)
        intents.append(intent)
        return intent

    owner = recovery._worker(directory)
    with (
        ledger(directory) as store,
        mock.patch.object(cleanup.ArchiveJournal, "reserve", capture),
        mock.patch.object(archive_file, "_close_directory", probe.observe),
    ):
        expected = primary
        if expected is None and probe.stage in {"publish", "owner"}:
            expected = probe.failure
        check = nullcontext() if expected is None else pytest.raises(type(expected))
        with check as raised, cleanup.managed(store, owner, graph.STEP, archive):
            if primary is not None:
                raise primary
        if raised is not None:
            assert raised.value is expected, "Replaced primary failure"
    (intent,) = intents
    assert intent.effect is jobs.Effect.CLEANUP, "Wrong effect"
    return intent


@pytest.fixture(params=["before", "after"])
def fault(request: pytest.FixtureRequest, stage: str) -> _CloseProbe:
    """Select the failing side of each directory close.

    Returns
    -------
    _CloseProbe
        A fresh single-use probe for the selected stage.
    """
    return _CloseProbe(stage, request.param)


@pytest.mark.parametrize("stage", _STAGES)
def test_failed_directory(
    tmp_path: Path, prepared: Archive, fault: _CloseProbe
) -> None:
    """A later close must never settle a failed directory release."""
    _verify_failed(tmp_path / "db", prepared, fault, None)


@pytest.mark.parametrize("stage", ["owner", "finish", "scope"])
@pytest.mark.parametrize("primary", [TimeoutError, asyncio.CancelledError])
def test_primary_directory(
    tmp_path: Path,
    prepared: Archive,
    fault: _CloseProbe,
    primary: type[BaseException],
) -> None:
    """A fault during unwinding must preserve the original exception."""
    _verify_failed(tmp_path / "db", prepared, fault, primary())


def _verify_failed(
    directory: Path, archive: Archive, probe: _CloseProbe, primary: BaseException | None
) -> None:
    """Require one attempt and verify the same pending intent after replay."""
    with mock.patch.object(
        cleanup.ArchiveJournal,
        "complete",
        autospec=True,
        side_effect=cleanup.ArchiveJournal.complete,
    ) as complete:
        try:
            intent = _exercise(directory, archive, probe, primary)
            assert probe.calls == 1, "Missed directory"
            assert archive.cleanup is Cleanup.RETAINED, "False absence"
            assert not archive._released(), "Lost directory failure"
            lost = cleanup.LostWorker(recovery._worker(directory), recovery._GONE)
            with ledger(directory) as reopened:
                assert not cleanup.recover_cleanup(
                    reopened, lost, graph.STEP, archive
                ), "False replay"
                last = recover(reopened, graph.JOB).attempts[-1]
                assert last.intent == intent, "Changed cleanup intent"
                assert last.outcome is None, "Acknowledged uncertain release"
            complete.assert_not_called()
        finally:
            probe.teardown()


def test_directory_success(tmp_path: Path, prepared: Archive) -> None:
    """Normal closure commits one result for the original intent."""
    directory = tmp_path / "db"
    probe = _CloseProbe("none", "none")
    intent = _exercise(directory, prepared, probe, None)
    assert tuple(probe.visited) == _STAGES, "Missing directory"
    assert prepared.cleanup is Cleanup.ABSENT, "Unexpected retention"
    with ledger(directory) as reopened:
        last = recover(reopened, graph.JOB).attempts[-1]
        assert last.intent == intent, "Changed intent"
        assert last.outcome is not None, "Missing release"
        assert last.outcome.result is jobs.Result.SUCCESS, "Failed cleanup"
