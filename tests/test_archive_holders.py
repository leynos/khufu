"""Independent archive readers outliving a test worker."""

import asyncio
import contextlib
import os
import sys
import typing as typ
from pathlib import Path
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger
from khufu.application.archive_cleanup import LostWorker, recover_cleanup
from khufu.application.job_controls import Observers
from khufu.application.jobs import recover
from khufu.domain import supervision as svc
from tests import job_fixture as graph
from tests import test_archive_recovery as recovery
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


if __name__ == "__main__":
    if len(sys.argv) == 2:
        _read(Path(sys.argv[1]))
    else:
        with mock.patch.object(recovery, "_export_fixture", _hold):
            recovery._restart(Path(sys.argv[1]), sys.argv[2], "export")
