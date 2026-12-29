"""Require supervised authority independently of a retained archive worker."""

import dataclasses as dc
import sqlite3
import typing as typ
from contextlib import closing, contextmanager
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application import archive_cleanup as cleanup
from khufu.application.job_controls import Observers
from khufu.application.jobs import advance, recover
from khufu.domain import jobs
from khufu.domain.ledger import Digest, LedgerError
from khufu.domain.submission import Mode
from tests import test_archive_recovery as recovery
from tests import test_archive_settlement as settlement
from tests.job_fixture import JOB, STEP
from tests.service_fixture import ABSENT_SERVICE
from tests.submission_fixture import snapshot

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from khufu.adapters.image_archive import Archive
    from khufu.domain.supervision import Attempt, Observation


@dc.dataclass(slots=True)
class _Window:
    """Change only the execution mode at one selected boundary."""

    directory: Path
    boundary: str
    mode: int | None
    calls: list[str] = dc.field(default_factory=list)
    retained: tuple[str, ...] = ()

    def invalidate(self, point: str) -> None:
        """Save the logical state immediately after an injected change."""
        if point != self.boundary:
            return
        with closing(sqlite3.connect(self.directory / "ledger.db")) as db, db:
            if self.mode is None:
                changed = db.execute(
                    "DELETE FROM execution_modes WHERE job=?", (JOB.value,)
                )
            else:
                if self.mode == 99:
                    db.execute("PRAGMA ignore_check_constraints=ON")
                changed = db.execute(
                    "UPDATE execution_modes SET mode=? WHERE job=?",
                    (self.mode, JOB.value),
                )
            assert changed.rowcount == 1, "Missing supervised mode"
        self.retained = snapshot(self.directory)

    @contextmanager
    def _cross(self, point: str) -> cabc.Generator[None]:
        """Record an external call before handing control back.

        Yields
        ------
        None
            The observed boundary after the competing write.
        """
        self.calls += [point]
        self.invalidate(point)
        yield

    def inspect(self, attempt: Attempt) -> Observation:
        """Invalidate the previous claim while observing the original worker.

        Returns
        -------
        Observation
            An independently confirmed absence.
        """
        assert attempt == recovery.OWNER.attempt, "Inspected a different worker"
        with self._cross("inspect"):
            return ABSENT_SERVICE

    @contextmanager
    def hold(self, environment: Digest, timeout: float) -> cabc.Generator[None]:
        """Retain the real lock while simulating a competing writer.

        Yields
        ------
        None
            Control inside the same lock as production.
        """
        with (
            EnvironmentLocks(self.directory).hold(environment, timeout),
            self._cross("lock"),
        ):
            yield

    def unchanged(self) -> None:
        """Reopen storage to distinguish rejection from a partial transition."""
        assert self.retained, "Fault boundary was not reached"
        with ledger(self.directory) as store:
            assert store.worker(JOB) == recovery.OWNER, "Lost matching invocation"
        assert snapshot(self.directory) == self.retained, "Changed durable evidence"


def _prepare(
    root: Path, boundary: str, mode: int | None
) -> tuple[Archive, _Window, cleanup.LostWorker]:
    """Bind the same fault window to manager inspection and worker locking.

    Returns
    -------
    tuple
        The supervised archive, boundary probe and matching worker.
    """
    archive = recovery.prepare_archive(root)
    window = _Window(root / "db", boundary, mode)
    worker = dc.replace(recovery._worker(window.directory), locks=window)
    lost = cleanup.LostWorker(worker, Observers(inspect=window.inspect))
    return archive, window, lost


@pytest.mark.parametrize("mode", [None, Mode.FOREGROUND])
@pytest.mark.parametrize("boundary", ["initial", "lock"])
def test_publication(tmp_path: Path, mode: Mode | None, boundary: str) -> None:
    """Reject publication for an unclassified or foreground job."""
    archive, window, lost = _prepare(tmp_path, boundary, mode)
    window.invalidate("initial")
    with (
        ledger(window.directory) as store,
        mock.patch.object(
            type(archive),
            "publish",
            side_effect=AssertionError("Unauthorized publication"),
        ) as publish,
    ):
        with (
            pytest.raises(jobs.TransitionError),
            recovery.supervised(store, lost.worker, STEP, archive),
        ):
            pass
        publish.assert_not_called()
    expected = ["lock"] if boundary == "lock" else []
    assert window.calls == expected, "Unauthorized lock"
    window.unchanged()


@pytest.mark.parametrize("mode", [None, Mode.FOREGROUND])
@pytest.mark.parametrize("boundary", ["initial", "inspect", "lock", "supervised"])
def test_recovery(tmp_path: Path, mode: Mode | None, boundary: str) -> None:
    """Recheck after each external wait before changing history."""
    archive, window, lost = _prepare(tmp_path, boundary, mode)
    directory = window.directory
    recovery._crash(directory, archive, "write")
    with ledger(directory) as store:
        advance(store, JOB, jobs.State.INTERRUPTED)
    window.invalidate("initial")
    with (
        ledger(directory) as store,
        mock.patch.object(
            type(archive), "resolve", autospec=True, side_effect=type(archive).resolve
        ) as resolve,
    ):
        assert not cleanup.recover_cleanup(store, lost, STEP, archive), (
            "Guessed release"
        )
    expected = {"initial": [], "inspect": ["inspect"]}.get(
        boundary, ["inspect", "lock"]
    )
    assert window.calls == expected, "Unexpected observation or lock"
    with ledger(directory) as reader:
        run = recover(reader, JOB)
        assert run.attempts[-1].outcome is None, "Manufactured confirmation"
        if boundary == "supervised":
            resolve.assert_called_once()
            assert run.state is jobs.State.RECONCILING, "Missed valid recovery"
        else:
            resolve.assert_not_called()
            window.unchanged()


@pytest.mark.parametrize("mode", [None, Mode.FOREGROUND])
def test_replay(tmp_path: Path, mode: Mode | None) -> None:
    """Replay a committed acknowledgement only with supervised ownership."""
    archive, window, lost = _prepare(tmp_path, "replay", mode)
    with ledger(window.directory) as store:
        with recovery.supervised(store, lost.worker, STEP, archive):
            recovery._export_fixture(archive)
        assert cleanup.recover_cleanup(store, lost, STEP, archive), "Missing success"
    assert window.calls == ["lock", "inspect", "lock"], "Missed supervised path"
    window.invalidate("replay")
    with ledger(window.directory) as reader:
        assert not cleanup.recover_cleanup(reader, lost, STEP, archive), "False replay"
    assert window.calls == ["lock", "inspect", "lock"], "Reinspected foreign work"
    window.unchanged()


@pytest.mark.parametrize("write", ["reserve", "evidence", "complete"])
def test_journal(tmp_path: Path, write: str) -> None:
    """Reject a newly ineligible owner at every independently reserved write."""
    archive = recovery.prepare_archive(tmp_path)
    window = _Window(tmp_path / "db", write, Mode.FOREGROUND)
    with ledger(window.directory) as store:
        journal = cleanup.ArchiveJournal(store, recovery.OWNER, STEP, archive.build)
        marker = Digest.of(b"marker")
        scope = Digest.of(b"scope")
        if write == "reserve":
            window.invalidate(write)
            with pytest.raises(jobs.TransitionError):
                journal.reserve(scope, marker)
        else:
            intent = journal.reserve(scope, marker)
            window.invalidate(write)
            if write == "evidence":
                with pytest.raises(jobs.TransitionError):
                    journal.evidence(intent, marker)
            else:
                with pytest.raises(jobs.TransitionError):
                    journal.complete(intent)
    window.unchanged()


def test_primary_error(tmp_path: Path) -> None:
    """Preserve the caller error if settlement loses authorization."""
    archive = recovery.prepare_archive(tmp_path)
    window = _Window(tmp_path / "db", "complete", None)
    worker = recovery._worker(window.directory)
    error = TimeoutError("caller")
    with (
        ledger(window.directory) as store,
        pytest.raises(TimeoutError, match="caller") as caught,
        recovery.supervised(store, worker, STEP, archive),
        mock.MagicMock(__exit__=mock.Mock(side_effect=error)),
    ):
        window.invalidate("complete")
    assert caught.value is error, "Settlement masked original failure"
    settlement._assert_unconfirmed(window.directory, archive)
    window.unchanged()


def test_malformed_mode(tmp_path: Path) -> None:
    """Surface a damaged mode before inspection or publication."""
    archive, window, lost = _prepare(tmp_path, "initial", 99)
    window.invalidate("initial")
    with ledger(window.directory) as store:
        with pytest.raises(LedgerError, match="invalid execution mode"):
            cleanup.recover_cleanup(store, lost, STEP, archive)
        with (
            pytest.raises(LedgerError, match="invalid execution mode"),
            recovery.supervised(store, lost.worker, STEP, archive),
        ):
            pass
    assert not window.calls, "Damaged mode reached external operation"
    window.unchanged()
