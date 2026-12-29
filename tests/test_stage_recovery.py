"""Exercise the private supervisor procedure after an abrupt staging exit."""

import asyncio
import contextlib
import os
import shutil
import signal
import stat
import sys
import typing as typ
import uuid
from pathlib import Path
from unittest import mock

import pytest

from khufu.adapters.frozen import freeze
from khufu.domain.images import Inputs

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_SETTINGS = Inputs("linux/amd64", "Dockerfile")
_BYTES = b"FROM scratch\n"
_DIRECTORY = os.O_DIRECTORY | os.O_NOFOLLOW


def _recover(root: Path, fd: int, name: str, status: int | None) -> None:
    """Remove only the pending child of this pinned workspace.

    Raises
    ------
    ValueError
        The child, workspace or publication state is uncertain.
    """
    info = os.fstat(fd)
    if not all((
        status == -signal.SIGKILL,
        os.path.samestat(info, root.lstat()),
        info.st_uid == os.geteuid(),
        info.st_mode & 0o777 == 0o700,
        [p.name for p in Path(f"/proc/self/fd/{fd}").iterdir()] == [name],
    )):
        msg = "Unsafe workspace"
        raise ValueError(msg)
    owner = os.open(name, _DIRECTORY, dir_fd=fd)
    try:
        pinned = Path(f"/proc/self/fd/{owner}")
        if [p.name for p in pinned.iterdir()] != ["pending"] or not stat.S_ISDIR(
            os.stat("pending", dir_fd=owner, follow_symlinks=False).st_mode
        ):
            msg = "Stage may be published"
            raise ValueError(msg)
        shutil.rmtree("pending", dir_fd=owner)
        assert not any(pinned.iterdir()), "Residual output"
    finally:
        os.close(owner)


@contextlib.contextmanager
def _interrupted(root: Path) -> cabc.Generator[tuple[int, str, Path, int | None]]:
    """Stop only the identified child and retain the original descriptor.

    Yields
    ------
    tuple
        Workspace descriptor, reservation name, pending path and exit status.
    """
    nonce = uuid.uuid4()
    fd = os.open(root, _DIRECTORY)

    status = None

    async def interrupt() -> None:
        """Wait for the copy barrier and record the actual process status."""
        nonlocal status
        argv = (sys.executable, "-m", "tests.test_stage_recovery", str(root), nonce.hex)
        pipe = asyncio.subprocess.PIPE
        child = await asyncio.create_subprocess_exec(*argv, stdout=pipe)
        try:
            assert child.stdout is not None, "Missing barrier pipe"
            pid = await asyncio.wait_for(child.stdout.read(32), 10)
            assert int(pid) == child.pid, "Unexpected child"
            with pytest.raises(ValueError, match="Unsafe workspace"):
                _recover(root, fd, nonce.hex, child.returncode)
        finally:
            child.kill()
            status = await asyncio.wait_for(child.wait(), 10)

    try:
        asyncio.run(interrupt())
        assert status == -signal.SIGKILL, "Unexpected child exit"
        pending = Path(f"/proc/self/fd/{fd}") / nonce.hex / "pending"
        assert (pending / "Dockerfile").read_bytes() == _BYTES, "Missing partial bytes"
        yield fd, nonce.hex, pending, status
    finally:
        os.close(fd)


@pytest.mark.parametrize("case", ["partial", "replacement", "link", "published"])
def test_supervised_loss(tmp_path: Path, case: str) -> None:
    """Use a real copy barrier and never select a neighbour by name."""
    src, root, other = (tmp_path / key for key in ("src", "private", "other"))
    for directory in (src, root, other):
        directory.mkdir(mode=0o700)
    (src / "Dockerfile").write_bytes(_BYTES)
    neighbour = freeze(src, other, _SETTINGS)
    original = neighbour.stage.stat()
    with _interrupted(root) as (fd, name, pending, status):
        if case == "partial":
            _recover(root, fd, name, status)
            assert not pending.exists(), "Leaked partial stage"
        else:
            saved = pending
            if case == "replacement":
                root.rename(tmp_path / "old")
                shutil.copytree(tmp_path / "old", root)
            elif case == "link":
                saved = pending.rename(tmp_path / "saved")
                pending.symlink_to(neighbour.stage)
            else:
                saved = pending.rename(pending.with_name(neighbour.stage.name))
            with pytest.raises(ValueError, match=r"Unsafe|published"):
                _recover(root, fd, name, status)
            assert (saved / "Dockerfile").read_bytes() == _BYTES, "Lost original"
            if case == "replacement":
                assert (root / name / "pending").is_dir(), "Removed decoy"
            if case == "link":
                assert pending.is_symlink(), "Removed substituted link"
        assert os.path.samestat(original, neighbour.stage.stat()), "Replaced neighbour"
        neighbour.verify()


if __name__ == "__main__":

    def pause(*_args: object, **_kwargs: object) -> typ.Never:
        """Notify the supervisor and wait for abrupt termination."""
        os.write(sys.stdout.fileno(), str(os.getpid()).encode())
        while True:
            signal.pause()

    with mock.patch("khufu.adapters.image_snapshot.digest", pause):
        base, slot = Path(sys.argv[1]), uuid.UUID(sys.argv[2])
        freeze(base.parent / "src", base, _SETTINGS, allocate=lambda: slot)
