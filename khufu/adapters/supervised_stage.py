"""One private workspace and one non-forking staging process per supervisor.

Coordinate the first copy with the child and retain its reservation across
interruption. Only the owner can publish or discard a verified partial copy.
"""

import asyncio
import contextlib
import dataclasses as dc
import signal
import socket
import tempfile
import typing as typ
import uuid
from pathlib import Path

import cuprum

from khufu.adapters import stage_handles, stage_peer
from khufu.adapters.commands import stage_child
from khufu.adapters.frozen import Frozen
from khufu.adapters.image_declaration import argument_digest, local_tag
from khufu.adapters.stage_handles import check
from khufu.domain.images import ImagePlan, Inputs

if typ.TYPE_CHECKING:
    import collections.abc as cabc


@dc.dataclass(slots=True)
class _Reservation:
    """Single-use authority valid only within the owning supervisor."""

    _pins: stage_handles.Pins
    _task: asyncio.Task[cuprum.CommandResult]
    _peer: socket.socket
    _pid: int
    _source: Path
    _settings: Inputs
    _wait_seconds: int
    _on_refusal: cabc.Callable[[], None] | None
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
        result = await asyncio.wait_for(self._task, self._wait_seconds)
        check(valid=result.pid == self.pid)
        return result.exit_code

    def expire(self) -> None:
        """Revoke this handle before descriptors can be reused."""
        self._spent = True

    def discard_partial(self) -> None:
        """Discard once after confirmed abrupt child death."""
        with _staging(self._on_refusal):
            check(
                valid=not self._spent and self._task.done(), reason="Writer unconfirmed"
            )
            self._spent = True
            check(valid=not self._task.cancelled(), reason="Writer unconfirmed")
            result = self._task.result()
            check(valid=result.pid == self.pid and result.exit_code == -signal.SIGKILL)
            stage_handles.discard_pinned_tree(self._pins)

    async def publish_stage(self) -> Frozen:
        """Release the acknowledgement and verify the completed fingerprint.

        Returns
        -------
        Frozen
            The ordinary verified build input.
        """
        with _staging(self._on_refusal):
            check(valid=not self._spent)
            self._spent = True
            self._pins.verify_lineage()
            await asyncio.get_running_loop().sock_sendall(self._peer, b"+")
            check(valid=await self.wait_for_stager() == 0)
            digest = stage_handles.only(self._pins.owner)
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


@dc.dataclass(frozen=True, slots=True)
class _Launch:
    """Allocate separate workspace and peer identifiers for one staging child."""

    token: uuid.UUID = dc.field(default_factory=uuid.uuid4)
    nonce: uuid.UUID = dc.field(default_factory=uuid.uuid4)
    connect_seconds: int = stage_peer.CONNECT_SECONDS
    wait_seconds: int = stage_peer.STAGE_SECONDS

    def prepare(
        self,
        stack: contextlib.ExitStack,
        source: Path,
        parent: Path,
        settings: Inputs,
    ) -> tuple[stage_peer.Request, int]:
        """Allocate a fresh root outside the build tree.

        Returns
        -------
        tuple[stage_peer.Request, int]
            The request and its pinned workspace descriptor.
        """
        source, parent = source.resolve(strict=True), parent.resolve(strict=True)
        check(valid=not parent.is_relative_to(source))
        root = Path(tempfile.mkdtemp(dir=parent))
        return stage_peer.Request(
            source, root, settings, self.nonce.hex
        ), stage_handles.pin(stack, root)


@contextlib.asynccontextmanager
async def supervise(
    source: Path,
    parent: Path,
    settings: Inputs,
    *,
    on_refusal: cabc.Callable[[], None] | None = None,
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
        with _staging(on_refusal):
            launch = _Launch()
            request, directory = launch.prepare(stack, source, parent, settings)
            token = launch.token.hex
            listener = stack.enter_context(
                socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            )
            listener.settimeout(0)
            listener.bind("\0" + token)
            listener.listen(1)
            with cuprum.observe(started):
                task = asyncio.create_task(stage_child(token).run(capture=False))
        try:
            with _staging(on_refusal):
                async with asyncio.timeout(launch.connect_seconds):
                    peer = stack.enter_context(await stage_peer.connect(listener, pid))
                    await request.handshake(peer)
                    pins = stage_handles.pin_pending(
                        stack, request.root, request.nonce, directory
                    )
            handle = _Reservation(
                pins,
                task,
                peer,
                pid.result(),
                request.source,
                settings,
                launch.wait_seconds,
                on_refusal,
            )
            try:
                yield handle
            finally:
                handle.expire()
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


@contextlib.contextmanager
def _staging(on_refusal: cabc.Callable[[], None] | None) -> cabc.Generator[None]:
    """Report only a supervisor operation, excluding the caller's own block.

    Yields
    ------
    None
        For example, the initial private workspace handshake.

    Raises
    ------
    OSError
        The underlying operation failed.
    ValueError
        Staging evidence was refused.
    """
    try:
        yield
    except OSError, ValueError:
        if on_refusal is not None:
            with contextlib.suppress(Exception):
                on_refusal()
        raise
