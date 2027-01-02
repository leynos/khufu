"""Capture a child's output in bounded memory under the caller's deadline.

The journal and node adapters share this transport. Each keeps its own policy
for exit status, stderr, overflow and timeout.
"""

import io
import typing as typ

import cuprum

if typ.TYPE_CHECKING:
    import asyncio


class ByteSink(io.StringIO):
    """Retain at most one byte beyond the limit while draining the child."""

    def __init__(self, limit: int) -> None:
        """For example, ByteSink(16) retains up to 17 bytes."""
        super().__init__()
        self.limit = limit

    def write(self, text: str, /) -> int:
        """Count bytes via Cuprum's lossless Latin-1 transport.

        Returns
        -------
        int
            Full consumed length even if overflow discarded the suffix.
        """
        available = self.limit + 1 - self.tell()
        if available:
            super().write(text[:available])
        return len(text)


async def run_bounded(
    command: cuprum.SafeCmd,
    out: ByteSink,
    err: ByteSink,
    deadline: asyncio.Timeout,
) -> int:
    """Drain a child into separate bounded sinks under the caller's deadline.

    Returns
    -------
    int
        Exit status only. For example, a zero status still requires the
        caller to check stderr and the retained byte count.
    """
    context = cuprum.ExecutionContext(
        stdout_sink=out, stderr_sink=err, encoding="latin-1", cancel_grace=0
    )
    async with deadline:
        result = await command.run(context=context, capture=False, echo=True)
    return result.exit_code
