"""Finite local image transport effects for a supervised worker.

The worker must guard each dispatch against a fresh authenticated target.
Neither kind's exit status nor the cluster name proves ownership or readiness.
"""

import asyncio
import contextlib
import dataclasses as dc
import io
import os
import typing as typ
from os import write as _write
from pathlib import Path

import cuprum
from cuprum.context import get_context

from khufu.adapters.commands import _LABEL, _kind, _podman, images
from khufu.domain.image_export import ImageMismatchError
from khufu.domain.image_nodes import unique

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.image_nodes import Node
    from khufu.domain.images import ImagePlan


async def inspect(plan: ImagePlan, expected: str) -> None:
    """Check the current tag before exporting, even on a warm host.

    Raises
    ------
    ImageMismatchError
        A failed lookup or changed image cannot authorize export.
    """
    async with asyncio.timeout(30):
        images.require_local()
        result = await images.inspect_image(plan).run()
    local = (result.stdout or "").strip().removeprefix("sha256:")
    if result.exit_code != 0 or "sha256:" + local != expected:
        msg = "Local build changed"
        raise ImageMismatchError(msg)


class _Writer(io.FileIO):
    """Latch storage failures while continuing to drain the child's pipe."""

    failed = False

    def write(self, b: cabc.Buffer, /) -> int:
        """Consume a chunk, for example discarding bytes after ENOSPC.

        Returns
        -------
        int
            Bytes consumed from the pipe, including discarded bytes.
        """
        size = memoryview(b).nbytes
        if not self.failed:
            try:
                self.failed = _write(self.fileno(), b) != size
            except OSError:
                self.failed = True
        return size


def _discard() -> io.TextIOWrapper:
    """Open a private sink for diagnostics, for example Podman progress.

    Returns
    -------
    io.TextIOWrapper
        An unretained stream owned by the caller.
    """
    return Path(os.devnull).open("w", encoding="utf-8")


@dc.dataclass(slots=True)
class WriterLifetime:
    """Track one publisher's save independently of the borrowed stream wrappers."""

    active: bool = False
    released: bool = True


@contextlib.contextmanager
def _duplicate(owner: WriterLifetime, stream: io.BufferedReader) -> cabc.Generator[int]:
    """Own the duplicate before a wrapper constructor can fail.

    Yields
    ------
    int
        A borrowed descriptor for the binary sink.
    """
    fd = os.dup(stream.fileno())
    owner.released = False
    try:
        yield fd
    finally:
        os.close(fd)
        owner.released = True


@contextlib.contextmanager
def _sinks() -> cabc.Generator[contextlib.ExitStack]:
    """Close wrappers and their duplicate without masking command failure.

    Yields
    ------
    contextlib.ExitStack
        Register the owner first so its borrowers close before it.
    """
    with contextlib.ExitStack() as sinks:
        try:
            yield sinks
        except BaseException as primary:
            try:
                sinks.close()
            except OSError:
                primary.add_note("Archive sink close failed")
            raise


async def save(
    plan: ImagePlan, stream: io.BufferedReader, lifetime: WriterLifetime | None = None
) -> None:
    """Write a single named image into the pre-created private file.

    Raises
    ------
    ImageMismatchError
        The engine did not complete the export.
    """
    images._check(plan)
    command = _podman(
        "--remote=false",
        "save",
        "--quiet",
        "--format",
        "oci-archive",
        plan.name,
    )
    if get_context().observe_hooks:
        msg = "Archive observers are unsupported"
        raise ImageMismatchError(msg)
    async with asyncio.timeout(300):
        images.require_local()
        with _sinks() as sinks:
            fd = sinks.enter_context(_duplicate(lifetime or WriterLifetime(), stream))
            writer = sinks.enter_context(_Writer(fd, "wb", closefd=False))
            sink = sinks.enter_context(io.TextIOWrapper(writer, encoding="latin-1"))
            discard = sinks.enter_context(_discard())
            context = cuprum.ExecutionContext(stdout_sink=sink, stderr_sink=discard)
            result = await command.run(capture=False, echo=True, context=context)
    stream.seek(0)
    if writer.failed or result.exit_code != 0:
        msg = "Image export failed"
        raise ImageMismatchError(msg)


class InvalidTargetError(ImageMismatchError):
    """Reject an invalid selector before handing an archive to kind."""


async def load(plan: ImagePlan, path: Path, cluster: str, node: Node) -> bool:
    """Load one node only. Never retry a failed load through a registry.

    Returns
    -------
    bool
        Command success only, requiring independent runtime inspection.

    Raises
    ------
    InvalidTargetError
        An unsafe selector cannot reach kind.
    """
    images._check(plan)
    if not all((
        _LABEL.fullmatch(cluster),
        unique((node,)),
        node.name.startswith(cluster + "-"),
    )):
        msg = "Invalid image target"
        raise InvalidTargetError(msg)
    command = _kind(
        "load",
        "image-archive",
        str(path),
        "--name",
        cluster,
        "--nodes",
        node.name,
        "--quiet",
    )
    context = cuprum.ExecutionContext(env={"KIND_EXPERIMENTAL_PROVIDER": "podman"})
    async with asyncio.timeout(120):
        images.require_local()
        result = await command.run(context=context, capture=False)
    return result.exit_code == 0
