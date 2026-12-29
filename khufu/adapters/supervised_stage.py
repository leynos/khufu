"""One private workspace and one non-forking staging process per supervisor."""

import asyncio
import contextlib
import dataclasses as dc
import json
import os
import shutil
import signal
import socket
import stat
import struct
import tempfile
import typing as typ
import uuid
from pathlib import Path

import cuprum

from khufu.adapters.commands import stage_child
from khufu.adapters.frozen import Frozen
from khufu.adapters.image_declaration import argument_digest, local_tag
from khufu.domain.images import ImagePlan, Inputs

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_MAX_BYTES = 8192
_PRIVATE = 0o700
_DIRECTORY = os.O_DIRECTORY | os.O_NOFOLLOW


def _check(*, valid: bool, reason: str = "Unsafe partial reservation") -> None:
    """Refuse uncertainty before any deletion.

    Raises
    ------
    ValueError
        For example, a pinned directory no longer matches its entry.
    """
    if not valid:
        raise ValueError(reason)


def _identity(fd: int, entry: os.stat_result) -> None:
    """Verify a pinned handle against its current directory entry."""
    info = os.fstat(fd)
    _check(valid=os.path.samestat(info, entry))
    _check(valid=info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == _PRIVATE)


def _only(fd: int) -> str:
    """Read at most two names without trusting a replaced path.

    Returns
    -------
    str
        The only child of the pinned parent.
    """
    with os.scandir(fd) as entries:
        item = next(entries, None)
        _check(valid=item is not None and next(entries, None) is None)
        return item.name if item else ""


@dc.dataclass(frozen=True, slots=True)
class _Pins:
    """Retain the workspace and both descendants through the decision."""

    path: Path
    root: int
    owner: int
    partial: int

    def verify_lineage(self, name: str = "pending") -> None:
        """Check the complete lineage, for example after child death."""
        nonce = self.path.parent.name
        _identity(self.root, self.path.parents[1].lstat())
        _check(valid=_only(self.root) == nonce and _only(self.owner) == name)
        _identity(self.owner, os.stat(nonce, dir_fd=self.root, follow_symlinks=False))
        _identity(self.partial, os.stat(name, dir_fd=self.owner, follow_symlinks=False))


def _discard_pinned_tree(pins: _Pins) -> None:
    """Remove only this still-private partial subtree."""
    pins.verify_lineage()
    _check(valid=shutil.rmtree.avoids_symlink_attacks)
    shutil.rmtree("pending", dir_fd=pins.owner)
    with os.scandir(pins.owner) as entries:
        _check(valid=next(entries, None) is None)


@dc.dataclass(slots=True)
class _Reservation:
    """Single-use authority valid only within the owning supervisor."""

    _pins: _Pins
    _task: asyncio.Task[cuprum.CommandResult]
    _peer: socket.socket
    _pid: int
    _source: Path
    _settings: Inputs
    _spent: bool = False

    @property
    def pid(self) -> int:
        """Identify the acknowledged process.

        Returns
        -------
        int
            The exact Cuprum start PID.
        """
        return self._pid

    @property
    def pending(self) -> Path:
        """Locate the original copy for inspection.

        Returns
        -------
        Path
            The private pending path.
        """
        return self._pins.path

    async def wait_for_stager(self) -> int:
        """Observe this child with a bounded wait.

        Returns
        -------
        int
            For example, the negative signal number after worker loss.
        """
        result = await asyncio.wait_for(self._task, 30)
        _check(valid=result.pid == self.pid)
        return result.exit_code

    def expire(self) -> None:
        """Revoke this handle before descriptors can be reused."""
        self._spent = True

    def discard_partial(self) -> None:
        """Discard once after confirmed abrupt child death."""
        _check(valid=not self._spent and self._task.done(), reason="Writer unconfirmed")
        self._spent = True
        _check(valid=not self._task.cancelled(), reason="Writer unconfirmed")
        result = self._task.result()
        _check(valid=result.pid == self.pid and result.exit_code == -signal.SIGKILL)
        _discard_pinned_tree(self._pins)

    async def publish_stage(self) -> Frozen:
        """Release the acknowledgement and verify the completed fingerprint.

        Returns
        -------
        Frozen
            The ordinary verified build input.
        """
        _check(valid=not self._spent)
        self._spent = True
        self._pins.verify_lineage()
        await asyncio.get_running_loop().sock_sendall(self._peer, b"+")
        _check(valid=await self.wait_for_stager() == 0)
        digest = _only(self._pins.owner)
        self._pins.verify_lineage(digest)
        nonce = self.pending.parent.name
        plan = ImagePlan(
            digest,
            nonce,
            self._settings,
            local_tag(nonce),
            argument_digest(self._settings),
        )
        result = Frozen(self._source, self.pending.with_name(digest), plan)
        result.verify()
        return result


def _pin(
    stack: contextlib.ExitStack, path: Path | str, parent: int | None = None
) -> int:
    """Open one directory for the lifetime of the guard.

    Returns
    -------
    int
        A descriptor that cannot follow a substituted link.
    """
    fd = os.open(path, _DIRECTORY, dir_fd=parent)
    stack.callback(os.close, fd)
    return fd


async def _connect(listener: socket.socket, pid: asyncio.Future[int]) -> socket.socket:
    """Authenticate the local peer before sending workspace information.

    Returns
    -------
    socket.socket
        A private packet stream to the exact child.
    """
    peer, _ = await asyncio.get_running_loop().sock_accept(listener)
    try:
        actual, uid, _ = struct.unpack(
            "3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        )
        _check(valid=actual == await pid and uid == os.geteuid())
    except BaseException:
        peer.close()
        raise
    return peer


@dc.dataclass(frozen=True, slots=True)
class _Request:
    """Bind all staging inputs to one private workspace."""

    source: Path
    root: Path
    directory: int
    settings: Inputs
    nonce: str = dc.field(default_factory=lambda: uuid.uuid4().hex)

    async def handshake(
        self, stack: contextlib.ExitStack, peer: socket.socket
    ) -> _Pins:
        """Pin the child workspace before dispatch and descendants after copy.

        Returns
        -------
        _Pins
            All three live descriptors for the same reservation.
        """
        loop = asyncio.get_running_loop()
        directory = self.directory
        options = self.settings
        data = [
            str(self.source),
            str(self.root),
            self.nonce,
            options.platform,
            options.recipe,
            options.arguments,
        ]
        request = json.dumps(data).encode()
        _check(valid=len(request) <= _MAX_BYTES)
        await loop.sock_sendall(peer, request)
        ack = await loop.sock_recv(peer, 33)
        _check(
            valid=ack == self.nonce.encode(), reason="Missing staging acknowledgement"
        )
        owner = _pin(stack, self.nonce, directory)
        partial = _pin(stack, "pending", owner)
        pins = _Pins(self.root / self.nonce / "pending", directory, owner, partial)
        pins.verify_lineage()
        return pins


def _prepare(
    stack: contextlib.ExitStack, source: Path, parent: Path, settings: Inputs
) -> _Request:
    """Allocate a fresh root outside the build tree.

    Returns
    -------
    _Request
        The absolute source, workspace and staging parameters.
    """
    source, parent = source.resolve(strict=True), parent.resolve(strict=True)
    _check(valid=not parent.is_relative_to(source))
    root = Path(tempfile.mkdtemp(dir=parent))
    return _Request(source, root, _pin(stack, root), settings)


@contextlib.asynccontextmanager
async def supervise(
    source: Path, parent: Path, settings: Inputs
) -> cabc.AsyncGenerator[_Reservation]:
    """Start one controlled freeze outside the source.

    Yields
    ------
    _Reservation
        A live one-shot decision between publication and observed loss.
    """
    pid = asyncio.get_running_loop().create_future()

    def started(event: cuprum.ExecEvent) -> None:
        """Bind kernel peer credentials to the exact Cuprum launch."""
        if event.phase == "start" and event.pid is not None:
            pid.set_result(event.pid)

    with contextlib.ExitStack() as stack:
        request = _prepare(stack, source, parent, settings)
        token = uuid.uuid4().hex
        listener = stack.enter_context(
            socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        )
        listener.settimeout(0)
        listener.bind("\0" + token)
        listener.listen(1)
        with cuprum.observe(started):
            task = asyncio.create_task(stage_child(token).run(capture=False))
        try:
            async with asyncio.timeout(10):
                peer = stack.enter_context(await _connect(listener, pid))
                pins = await request.handshake(stack, peer)
            handle = _Reservation(
                pins, task, peer, pid.result(), request.source, settings
            )
            try:
                yield handle
            finally:
                handle.expire()
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
