"""Private archive ownership, fault handling and concrete export effects."""

import asyncio
import contextlib
import dataclasses as dc
import os
import typing as typ
from pathlib import Path
from unittest import mock

import cuprum
import pytest
from cmd_mox import CmdMox, Invocation
from image_archive_fixture import image_tar

from khufu.adapters import archive_file
from khufu.adapters.commands import image_transfer
from khufu.adapters.frozen import freeze
from khufu.adapters.image_archive import Archive, Cleanup
from khufu.domain.image_export import ImageMismatchError
from khufu.domain.image_nodes import Node
from khufu.domain.image_receipts import ImageReceipt, Phase
from khufu.domain.images import Inputs
from khufu.domain.ledger import Digest


def _descriptor(archive: Archive) -> Path:
    """Locate a live test reservation.

    Returns
    -------
    Path
        Process-local archive descriptor.
    """
    return Path(f"/proc/{os.getpid()}/fd/{archive._owned().fileno()}")


@pytest.fixture
def archive(tmp_path: Path) -> Archive:
    """Reserve a real stage outside the source.

    Returns
    -------
    Archive
        An unused archive bound to a successful test build.
    """
    source = tmp_path / "source"
    source.mkdir()
    (source / "Dockerfile").write_bytes(b"FROM scratch")
    frozen = freeze(source, tmp_path, Inputs("linux/amd64", "Dockerfile"))
    build = dc.replace(
        ImageReceipt.reserve(frozen.plan),
        phase=Phase.SUCCEEDED,
        identity="sha256:" + "a" * 64,
    )
    return Archive(Digest.of(b"job"), frozen, build)


@pytest.mark.parametrize("change", ["partial", "empty", "link"])
def test_interrupt(archive: Archive, change: str) -> None:
    """Keep cancellation primary and remove only the owned partial output."""

    def fail() -> None:
        """Interrupt the operation.

        Raises
        ------
        asyncio.CancelledError
            Expected primary failure.
        """
        with archive.reserve():
            path = _descriptor(archive)
            assert not archive.frozen.archive.exists(), "Published archive"
            assert path.stat().st_nlink == 0, "Named inode"
            assert path.stat().st_mode & 0o777 == 0o600, "Public archive"
            if change == "partial":
                path.write_bytes(b"partial")
            if change == "link":
                target = archive.frozen.archive
                with (
                    archive_file.directory(target) as root,
                    pytest.raises(FileNotFoundError),
                ):
                    os.link(path, target.name, dst_dir_fd=root)
            raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        fail()
    assert archive.cleanup is Cleanup.ABSENT, "Lost cleanup result"
    assert not archive.frozen.archive.exists(), "Leaked partial archive"


@pytest.mark.parametrize("change", ["foreign", "link", "fifo", "directory"])
def test_replacement(archive: Archive, change: str) -> None:
    """A replacement must survive even if the primary operation fails."""
    path = archive.frozen.archive

    def fail() -> None:
        """Interrupt the operation.

        Raises
        ------
        RuntimeError
            Expected primary failure.
        """
        with archive.reserve():
            match change:
                case "foreign":
                    path.write_bytes(b"other job")
                    path.chmod(0o600)
                case "link":
                    path.symlink_to(archive.frozen.stage)
                case "fifo":
                    os.mkfifo(path)
                case _:
                    path.mkdir()
            raise RuntimeError("primary")

    with pytest.raises(RuntimeError, match="primary"):
        fail()
    assert archive.cleanup is Cleanup.RETAINED, "Claimed removal"
    assert path.exists(), "Removed foreign entry"


@pytest.mark.parametrize("exit_code", [0, 125])
def test_commands(archive: Archive, exit_code: int) -> None:
    """One bounded node effect cannot pull on failure or repeat after drift."""
    path = archive.frozen.archive
    name = archive.build.name
    data, identity = image_tar(name)
    archive.build = dc.replace(archive.build, identity=identity)
    node = Node("demo-worker", "a" * 64, "linux/amd64")
    with CmdMox() as mox, archive.reserve():
        path = _descriptor(archive)
        expected = ("--remote=false", "image", "inspect", "--format", "{{.Id}}", name)
        save = (
            "--remote=false",
            "save",
            "--quiet",
            "--format",
            "oci-archive",
            name,
        )
        calls = []

        def intercept(call: Invocation) -> tuple[str, str, int]:
            """Write only when Podman receives the precise save arguments.

            Returns
            -------
            tuple
                Bounded process result.
            """
            calls.append(tuple(call.args))
            if tuple(call.args) == save:
                path.write_bytes(data)
                return "", "", 0
            return identity, "", 0

        mox.mock("podman").with_stdin("").times(2).runs(intercept)
        mox.mock("kind").with_args(
            "load",
            "image-archive",
            str(path),
            "--name",
            "demo",
            "--nodes",
            node.name,
            "--quiet",
        ).with_env({"KIND_EXPERIMENTAL_PROVIDER": "podman"}).with_stdin("").returns(
            exit_code=exit_code
        )
        mox.replay()
        export = asyncio.run(archive.export())
        assert calls == [expected, save], "Unexpected engine calls"
        assert export.archive == Digest.of(data), "Missing archive measurement"
        assert export.selected.config == identity, "Incorrect config"
        with pytest.raises(ImageMismatchError, match="Invalid image target"):
            asyncio.run(archive.load(export, "other", node))
        with pytest.raises(ImageMismatchError, match="Mismatched import"):
            asyncio.run(
                archive.load(export, "demo", dc.replace(node, platform="linux/arm64"))
            )
        path.write_bytes(data + b"x")
        with pytest.raises(ImageMismatchError, match="archive changed"):
            asyncio.run(archive.load(export, "demo", node))
        path.write_bytes(data)
        result = asyncio.run(archive.load(export, "demo", node))
        assert result == (exit_code == 0), "Lost load failure"
        with pytest.raises(ImageMismatchError, match="Unresolved archive reader"):
            asyncio.run(archive.load(export, "demo", node))
    assert archive.cleanup is Cleanup.RETAINED, "Unproved reader closure"
    assert not path.exists(), "Retained export"


@pytest.mark.parametrize("phase", ["inspect", "save", "load", "after"])
def test_cancel(archive: Archive, phase: str) -> None:
    """Deliver actual task cancellation at each async command boundary."""
    path = archive.frozen.archive
    data, identity = image_tar(archive.build.name)
    archive.build = dc.replace(archive.build, identity=identity)
    seen = []

    async def command(cmd: cuprum.SafeCmd, **_options: object) -> mock.Mock:
        """Block a single dispatch after simulating a partial write.

        Returns
        -------
        mock.Mock
            A controlled result for completed commands.
        """
        current = (
            "inspect"
            if "inspect" in cmd.argv
            else "save"
            if "save" in cmd.argv
            else "load"
        )
        seen.append(current)
        if current == "save":
            _descriptor(archive).write_bytes(data[:50] if phase == "save" else data)
        if current == phase:
            await asyncio.Event().wait()
        return mock.Mock(exit_code=0, stdout=identity)

    async def transfer() -> None:
        """Hold the receipt until after the final load."""
        with archive.reserve():
            export = await archive.export()
            await archive.load(
                export, "demo", Node("demo-worker", "a" * 64, "linux/amd64")
            )
            seen.append("after")
            await asyncio.Event().wait()

    async def cancel() -> None:
        """Cancel only after observing the intended checkpoint."""
        task = asyncio.create_task(transfer())
        await asyncio.sleep(0)
        assert seen[-1] == phase, "Cancelled at wrong checkpoint"
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    with mock.patch.object(cuprum.SafeCmd, "run", command):
        asyncio.run(cancel())
    expected = Cleanup.RETAINED if phase in {"load", "after"} else Cleanup.ABSENT
    assert archive.cleanup is expected, "Unconfirmed cleanup"
    assert not path.exists(), "Cancellation leak"


def test_collision(archive: Archive) -> None:
    """A competing reservation can neither replace nor acquire a live file."""
    competitor = dc.replace(archive, job=Digest.of(b"other"))
    with pytest.raises(ImageMismatchError, match="Inactive"):
        asyncio.run(archive.export())
    path = archive.frozen.archive
    path.write_bytes(b"other")
    with contextlib.ExitStack() as stack, pytest.raises(FileExistsError):
        stack.enter_context(archive.reserve())
    assert path.read_bytes() == b"other", "Overwrote previous entry"
    path.unlink()
    with archive.reserve(), competitor.reserve():
        assert not _descriptor(archive).samefile(_descriptor(competitor)), "Shared"
        assert competitor.owner != archive.owner, "Reused job identity"
    with (
        contextlib.ExitStack() as stack,
        pytest.raises(ImageMismatchError, match="Spent"),
    ):
        stack.enter_context(archive.reserve())


@pytest.mark.parametrize("operation", ["save", "inspect", "tag"])
def test_failed_dispatch(archive: Archive, operation: str) -> None:
    """An engine failure and a changed tag both prevent subsequent dispatch."""
    local = "wrong" if operation == "tag" else archive.build.identity
    status = 1 if operation == "inspect" else 0
    responses = [mock.Mock(exit_code=status, stdout=local), mock.Mock(exit_code=1)]
    with mock.patch.object(cuprum.SafeCmd, "run", side_effect=responses) as run:
        with pytest.raises(ImageMismatchError), archive.reserve():
            asyncio.run(archive.export())
        expected = 2 if operation == "save" else 1
        assert run.await_count == expected, "Retried after refusal"
    assert archive.cleanup is Cleanup.ABSENT, "Leaked failed export"


def test_cleanup_failure(archive: Archive) -> None:
    """An unknown directory state preserves the primary failure."""
    path = archive.frozen.archive
    primary = TimeoutError()
    with (
        pytest.raises(TimeoutError) as caught,
        archive.reserve(),
        mock.MagicMock(__exit__=mock.Mock(side_effect=primary)),
    ):
        path.write_bytes(b"other")
    assert caught.value is primary, "Lost primary failure"
    actual = archive.cleanup, path.is_file()
    assert actual == (Cleanup.RETAINED, True), "Reported false absence"


def test_private_parent(archive: Archive) -> None:
    """A public reservation must be refused before any export."""
    root = archive.frozen.archive.parent
    root.chmod(0o755)
    with (
        contextlib.ExitStack() as stack,
        pytest.raises(ImageMismatchError, match="Unowned"),
    ):
        stack.enter_context(archive.reserve())
    assert not archive.frozen.archive.exists(), "Created public archive"


def test_setup_error(archive: Archive) -> None:
    """A stream setup failure must close the pinned descriptor and clean up."""
    opened = []

    def failed(fd: int, *_args: object, **_kwargs: object) -> typ.Never:
        """Observe the descriptor at an unsuccessful handoff.

        Raises
        ------
        OSError
            Simulated stream setup error.
        """
        opened.append(fd)
        raise OSError("handoff")

    with (
        mock.patch.object(os, "fdopen", failed),
        pytest.raises(OSError, match="handoff"),
        contextlib.ExitStack() as stack,
    ):
        stack.enter_context(archive.reserve())
    assert archive.cleanup is Cleanup.ABSENT, "Leaked private file"
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(opened[0])


def test_simultaneous(archive: Archive, tmp_path: Path) -> None:
    """Two active attempts for the same source must have disjoint ownership."""
    other = freeze(archive.frozen.source, tmp_path, archive.frozen.plan.parameters)
    build = ImageReceipt.reserve(other.plan).advance(Phase.DISPATCHING)
    second = Archive(
        archive.job,
        other,
        build.advance(Phase.SUCCEEDED, identity=archive.build.identity),
    )
    first_path = archive.frozen.archive
    with archive.reserve():
        first_path = _descriptor(archive)
        first_path.write_bytes(b"first")
        with second.reserve():
            assert first_path != other.archive, "Shared path"
            assert archive.owner != second.owner, "Shared receipt"
            _descriptor(second).write_bytes(b"second")
        assert not other.archive.exists(), "Retained second"
        assert first_path.read_bytes() == b"first", "Damaged first"
    assert not first_path.exists(), "Retained first"


def test_local_only(archive: Archive, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject inherited remote selection at all three dispatch boundaries."""
    monkeypatch.setenv("CONTAINER_HOST", "tcp://invalid")
    plan = archive.frozen.plan
    path = archive.frozen.archive
    node = Node("demo-worker", "a" * 64, "linux/amd64")
    with mock.patch.object(cuprum.SafeCmd, "run") as run:
        with pytest.raises(ValueError, match="rootless"):
            asyncio.run(image_transfer.inspect(plan, "unused"))
        with pytest.raises(ValueError, match="rootless"), archive.reserve():
            asyncio.run(image_transfer.save(plan, archive._owned()))
        with pytest.raises(ValueError, match="rootless"):
            asyncio.run(image_transfer.load(plan, path, "demo", node))
        run.assert_not_called()


def test_last_moment_replacement(archive: Archive) -> None:
    """Closing the reservation must never remove an independently created file."""
    path = archive.frozen.archive
    foreign = path.with_suffix(".foreign")
    foreign.write_bytes(b"other job")
    identity = foreign.stat()
    with (
        mock.patch.object(type(path), "unlink", autospec=True) as unlink,
        archive.reserve(),
    ):
        assert not path.exists(), "Exposed a named reservation"
        foreign.replace(path)
    unlink.assert_not_called()
    assert path.exists(), "Deleted a replacement"
    assert os.path.samestat(identity, path.stat()), "Changed inode"
    assert path.read_bytes() == b"other job", "Changed contents"
    assert archive.cleanup is Cleanup.RETAINED, "Claimed absence"
