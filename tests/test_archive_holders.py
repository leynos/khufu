"""Independent archive readers outliving a test worker."""

import asyncio
import contextlib
import os
import signal
import sys
import tempfile
import typing as typ
from pathlib import Path

import pytest
from hypothesis import given, settings, strategies

from khufu.adapters.ledger import ledger
from khufu.application.archive_cleanup import LostWorker, recover_cleanup
from khufu.application.job_controls import Observers
from khufu.application.jobs import advance, recover
from khufu.application.lifecycle import resume
from khufu.domain import jobs
from khufu.domain import supervision as svc
from khufu.domain.ledger import Job
from tests import job_fixture as graph
from tests import test_archive_recovery as recovery
from tests.image_archive_fixture import image_tar
from tests.image_fixture import OWNER
from tests.service_fixture import ABSENT_SERVICE
from tests.test_archive_recovery import prepared as prepared

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.adapters.image_archive import Archive


def _hold(archive: Archive) -> typ.Never:
    """Expose the actual anonymous file until the other interpreter opens it."""
    os.write(archive._owned().fileno(), b"still readable")
    print(archive._descriptor_path(), flush=True)
    sys.stdin.buffer.read(1)
    os._exit(os.EX_TEMPFAIL)


def _read(path: Path) -> None:
    """Confirm bytes remain readable after worker termination."""
    with path.open("rb") as stream:
        os.write(sys.stdout.fileno(), b"ready\n")
        sys.stdin.buffer.read(1)
        print(stream.read().decode("ascii"), flush=True)
        sys.stdin.buffer.read(1)


@contextlib.asynccontextmanager
async def _child(*args: str) -> cabc.AsyncGenerator[asyncio.subprocess.Process]:
    """Run only the fixture interpreter and reap it even on assertion failure.

    Yields
    ------
    asyncio.subprocess.Process
        A single test worker or reader.

    Raises
    ------
    TimeoutError
        A child failed to exit on pipe closure.
    """
    child = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "tests.test_archive_holders",
        *args,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
    )
    try:
        yield child
    finally:
        if child.stdin:
            child.stdin.close()
        try:
            await asyncio.wait_for(child.wait(), 3)
        except TimeoutError:
            child.kill()
            await child.wait()
            raise


def _pending(directory: Path, archive: Archive, seen: svc.Observation) -> None:
    """Require independent reader loss even after verified manager loss."""
    lost = LostWorker(recovery._worker(directory), Observers(inspect=lambda _: seen))
    with ledger(directory) as store:
        owner = store.worker(graph.JOB)
        assert owner is not None, "Missing worker"
        assert owner.confirmed_loss(seen), "Did not reach verified worker loss"
        assert not recover_cleanup(store, lost, graph.STEP, archive), "False cleanup"
        attempt = recover(store, graph.JOB).attempts[-1]
        assert not attempt.outcome, "Acknowledged unresolved cleanup"


async def _exercise(directory: Path, archive: Archive, seen: svc.Observation) -> None:
    """Exchange readiness over pipes with no timing assumptions."""
    async with _child(str(directory), archive.build.nonce) as worker:
        assert worker.stdout, "Missing worker stdout"
        assert worker.stdin, "Missing worker pipes"
        path = (await worker.stdout.readline()).decode().strip()
        assert path.startswith(f"/proc/{worker.pid}/fd/"), "Lost descriptor path"
        async with _child(path) as reader:
            assert reader.stdout, "Missing reader stdout"
            assert reader.stdin, "Missing reader pipes"
            assert await reader.stdout.readline() == b"ready\n", "No live reader"
            worker.stdin.write(b"x")
            assert await worker.wait() == os.EX_TEMPFAIL, "Worker did not exit"
            reader.stdin.write(b"x")
            assert await reader.stdout.readline() == b"still readable\n", "No bytes"
            for _ in range(2):
                _pending(directory, archive, seen)
            reader.stdin.close()
            assert await reader.wait() == 0, "Reader did not exit"
    _pending(directory, archive, seen)


@pytest.mark.parametrize(
    "seen",
    [
        ABSENT_SERVICE,
        svc.Observation(
            svc.Load.PRESENT,
            svc.Activity.IDLE,
            svc.Outcome.SUCCESS,
            OWNER.invocation or "",
        ),
    ],
)
def test_surviving_reader(
    tmp_path: Path, prepared: Archive, seen: svc.Observation
) -> None:
    """Manager state alone cannot establish closure, even after both exits."""
    asyncio.run(asyncio.wait_for(_exercise(tmp_path / "db", prepared, seen), 20))


def _replay(directory: Path, archive: Archive, action: str, *, committed: bool) -> None:
    """Check recovery against the original publisher's durable outcome."""
    lost = LostWorker(recovery._worker(directory), recovery._GONE)
    with ledger(directory) as store:
        job = store.lookup(Job, graph.JOB)
        assert job is not None, "Missing job"
        previous = recover(store, graph.JOB)
        match action:
            case "resume":
                expected = (
                    jobs.State.INDETERMINATE if committed else jobs.State.RECONCILING
                )
                assert resume(store, job, observers=lost.checks) is expected, (
                    "Wrong recovery"
                )
            case "cleanup":
                actual = recover_cleanup(store, lost, graph.STEP, archive)
                assert actual is committed, "Changed publisher decision"
    with ledger(directory) as store:
        run = recover(store, graph.JOB)
        assert run.attempts == previous.attempts, "Replay changed durable attempts"
        _, attempt = run.attempts
        assert attempt.intent.effect is jobs.Effect.CLEANUP, "Lost cleanup intent"
        if committed:
            assert attempt.outcome is not None, "Lost confirmation"
            assert attempt.outcome.result is jobs.Result.SUCCESS, "Changed outcome"
            recovery._assert_receipt(store, attempt, image_tar(archive.build.name)[0])
        else:
            assert jobs.pending_archive(run), "Lost unresolved intent"
            assert attempt.outcome is None, "Invented a close observation"


@pytest.mark.parametrize("committed", [False, True])
@settings(max_examples=6, deadline=None)
@given(actions=strategies.permutations(("read", "cleanup", "resume", "cleanup")))
def test_archive_replay(actions: list[str], *, committed: bool) -> None:
    """Reopen after each action following normal release or loss of both processes."""
    with tempfile.TemporaryDirectory() as root:
        path = Path(root)
        directory = path / "db"
        archive = recovery.prepare_archive(path)
        if committed:
            recovery._restart(directory, archive.build.nonce, "return")
        else:
            exercise = _exercise(directory, archive, ABSENT_SERVICE)
            asyncio.run(asyncio.wait_for(exercise, 20))
        with ledger(directory) as store:
            advance(store, graph.JOB, jobs.State.INTERRUPTED)
        for action in actions:
            _replay(directory, archive, action, committed=committed)


def _participant(*args: str) -> None:
    """Run the reader or the publishing worker for one descriptor handoff."""
    if len(args) == 1:
        _read(Path(args[0]))
    else:
        from unittest import mock

        with mock.patch.object(recovery, "_export_fixture", _hold):
            recovery._restart(Path(args[0]), args[1], "export")


def test_reader_unwind(
    tmp_path: Path, prepared: Archive, capfd: pytest.CaptureFixture[str]
) -> None:
    """A cooperative exit can acknowledge close even if the reader lost its pipe."""
    from unittest import mock

    directory = tmp_path / "db"
    descriptors: list[Path] = []

    def handoff(size: int) -> bytes:
        """Use the published descriptor before the worker unwinds.

        Returns
        -------
        bytes
            End of input on the worker pipe.
        """
        assert size == 1, "Unbounded pipe read"
        path = Path(capfd.readouterr().out.strip())
        assert path.stat().st_nlink == 0, "Exposed a named file"
        descriptors.append(path)
        with mock.patch.object(sys, "stdin") as disconnected:
            disconnected.buffer.read.return_value = b""
            _participant(str(path))
        assert capfd.readouterr().out == "ready\nstill readable\n", "Lost bytes"
        return b""

    control = mock.Mock()
    control.buffer.read.configure_mock(side_effect=handoff)
    with (
        mock.patch.object(sys, "stdin", control),
        mock.patch.object(os, "_exit", side_effect=SystemExit) as exit_process,
        pytest.raises(SystemExit),
    ):
        _participant(str(directory), prepared.build.nonce)
    exit_process.assert_called_once_with(os.EX_TEMPFAIL)
    (descriptor,) = descriptors
    assert not descriptor.exists(), "Worker descriptor still open"
    with ledger(directory) as store:
        _, cleanup = recover(store, graph.JOB).attempts
        assert cleanup.outcome is not None, "Missing release after unwinding"
        assert cleanup.outcome.result is jobs.Result.SUCCESS, "Failed release"


def test_reap_blocked_reader(tmp_path: Path) -> None:
    """Closing stdin cannot wake a child blocked opening an unrelated pipe."""
    path = tmp_path / "unopened"
    os.mkfifo(path)

    async def blocked() -> None:
        """Verify the child is reaped before reporting the timeout."""
        with pytest.raises(TimeoutError):
            async with _child(str(path)) as child:
                assert child.returncode is None, "Missing live child"
        assert child.returncode == -signal.SIGKILL, "Unreaped blocked reader"

    asyncio.run(blocked())


if __name__ == "__main__":
    _participant(*sys.argv[1:])
