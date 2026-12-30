"""Bound projection effects for the local Podman inspection adapter."""

import typing as typ

from khufu.adapters.commands.creation_window import run_bounded

if typ.TYPE_CHECKING:
    import asyncio
    import collections.abc as cabc

    import cuprum

    from khufu.adapters.commands.creation_window import ByteSink


class RefusalError(ValueError):
    """Fixed diagnostic category, excluding process output."""


async def read(
    prepare: cabc.Callable[[], cuprum.SafeCmd],
    sink: cabc.Callable[[int], ByteSink],
    deadline: asyncio.Timeout,
    limit: int,
) -> str:
    """Collect a single bounded command projection.

    Returns
    -------
    str
        A byte-preserving projection for the wire decoder.

    Raises
    ------
    RefusalError
        For example, a successful command producing stderr is refused.
    """
    command = prepare()
    out, err = sink(limit), sink(limit)
    try:
        status = await run_bounded(command, out, err, deadline)
    except TimeoutError:
        raise RefusalError("timeout") from None
    _check(status, err.tell(), out.tell(), limit)
    return out.getvalue()


def _check(status: int, stderr: int, stdout: int, limit: int) -> None:
    """Refuse even valid output if the process reported an error.

    Raises
    ------
    RefusalError
        For example, stderr on a successful command.
    """
    if status:
        raise RefusalError("status")
    if stderr:
        raise RefusalError("stderr")
    if stdout > limit:
        raise RefusalError("overflow")
